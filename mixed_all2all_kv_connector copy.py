#!/usr/bin/env python3
"""
混合运行 all2all 和分布式 KV 操作的脚本（使用 LMCache MooncakeConnector）
- all2all 操作在一个线程中运行
- KV cache 操作（使用 LMCache 的 MooncakeConnector）在另一个线程中运行
"""

import os
import sys
import time
import threading
import asyncio
from typing import Optional

import torch
import torch.distributed as dist

try:
    from lmcache.config import LMCacheEngineMetadata
    from lmcache.utils import CacheEngineKey
    from lmcache.v1.config import LMCacheEngineConfig
    from lmcache.v1.memory_management import (
        MemoryFormat,
        MemoryObj,
        PagedCpuGpuMemoryAllocator,
    )
    from lmcache.v1.storage_backend.local_cpu_backend import LocalCPUBackend
    from lmcache.v1.storage_backend.connector.mooncakestore_connector import (
        MooncakestoreConnector,
        MooncakeStoreConfig,
    )
except ImportError as e:
    print(f"Failed to import LMCache modules: {e}")
    print("Please ensure LMCache is properly installed")
    sys.exit(1)


class All2AllWorker:
    """负责执行 all2all 操作的工作线程"""
    
    def __init__(self, rank: int, world_size: int, device: str, stop_event: threading.Event):
        self.rank = rank
        self.world_size = world_size
        self.device = device
        self.stop_event = stop_event
        self.iteration = 0
        self.dtype = torch.float32
        
    def run(self):
        """持续执行 all2all 操作"""
        print(f"[All2All-{self.rank}] Worker started")
        
        while not self.stop_event.is_set():
            try:
                # 1. Rank 0 生成 traffic matrix 并广播
                if self.rank == 0:
                    traffic_matrix = torch.randint(
                        low=30 * 1024 * 1024,   # 30MB
                        high=60 * 1024 * 1024,  # 60MB
                        size=(self.world_size, self.world_size),
                        device=self.device,
                        dtype=torch.int64
                    )
                else:
                    traffic_matrix = torch.empty(
                        (self.world_size, self.world_size), 
                        device=self.device, 
                        dtype=torch.int64
                    )
                
                dist.broadcast(traffic_matrix, src=0)
                
                # 2. 获取每个 rank 的 output/input splits
                my_output_splits_count = traffic_matrix[self.rank]
                my_input_splits_count = traffic_matrix[:, self.rank]
                
                output_splits_list = my_output_splits_count.tolist()
                input_splits_list = my_input_splits_count.tolist()
                
                total_send_elements = sum(output_splits_list)
                total_recv_elements = sum(input_splits_list)
                
                # 3. 创建发送和接收 tensor
                send_tensor = torch.randn(
                    (total_send_elements,),
                    device=self.device,
                    dtype=self.dtype
                )
                recv_tensor = torch.empty(
                    (total_recv_elements,),
                    device=self.device,
                    dtype=self.dtype
                )
                
                # 4. 执行 all_to_all
                dist.barrier()
                start_time = time.time()
                
                dist.all_to_all_single(
                    recv_tensor, send_tensor,
                    input_splits_list,
                    output_splits_list
                )
                
                torch.cuda.synchronize()
                elapsed = time.time() - start_time
                
                self.iteration += 1
                
                if self.rank == 0 and self.iteration % 10 == 0:
                    total_mb = (total_send_elements * 4) / (1024 * 1024)  # float32 = 4 bytes
                    print(f"[All2All-{self.rank}] Iteration {self.iteration}: "
                          f"{total_mb:.2f}MB transferred in {elapsed*1000:.2f}ms")
                
                # 短暂休眠
                time.sleep(0.3)
                
            except Exception as e:
                print(f"[All2All-{self.rank}] Error in iteration {self.iteration}: {e}")
                break
        
        print(f"[All2All-{self.rank}] Worker stopped after {self.iteration} iterations")


class KVWorkerWithConnector:
    """使用 LMCache MooncakeConnector 的 KV worker"""
    
    def __init__(self, rank: int, world_size: int, device: str, stop_event: threading.Event):
        self.rank = rank
        self.world_size = world_size
        self.device = device
        self.stop_event = stop_event
        self.iteration = 0
        
        self.connector: Optional[MooncakestoreConnector] = None
        self.local_cpu_backend: Optional[LocalCPUBackend] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        
    def setup_connector(self):
        """初始化 Mooncake Connector"""
        print(f"[KV-{self.rank}] Setting up MooncakeConnector...")
        
        # 创建新的 event loop
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        # 获取 master server 地址
        master_server = os.getenv("MASTER_SERVER", "10.0.14.1:50052")
        
        # 配置 LMCache
        # remote_url 格式: mooncakestore://host:port
        lmcache_config = LMCacheEngineConfig(
            chunk_size=256,
            local_cpu=False,
            remote_url=f"mooncakestore://{master_server}",
            remote_serde="naive",
            extra_config={
                "local_hostname": os.getenv("LOCAL_HOSTNAME", f"10.0.14.1"),
                "metadata_server": os.getenv("MC_METADATA_SERVER", "http://127.0.0.1:8080/metadata"),
                "global_segment_size": 3200 * 1024 * 1024,
                "local_buffer_size": 512 * 1024 * 1024,
                "protocol": os.getenv("PROTOCOL", "rdma"),
                "device_name": os.getenv("DEVICE_NAME", "rocep26s0f0,rocep62s0f0"),
                "master_server_address": master_server,
                "transfer_timeout": 5,
                "storage_root_dir": "",
                "prefer_local_alloc": False,
                "save_chunk_meta": False,  # 不保存元数据以获得更好性能
            }
        )
        
        # 创建 metadata
        # 注意：kv_shape 格式为 (num_layer, 2, chunk_size, num_kv_head, head_size)
        metadata = LMCacheEngineMetadata(
            model_name="test_model",
            world_size=self.world_size,
            worker_id=self.rank,
            fmt="KV_2LTD",  # 使用字符串格式
            kv_dtype=torch.float16,
            kv_shape=(32, 2, 256, 8, 128),  # (num_layer, 2, chunk_size, num_kv_head, head_size)
        )
        
        # 创建 LocalCPUBackend
        self.local_cpu_backend = LocalCPUBackend(
            config=lmcache_config,
            metadata=metadata,
            dst_device=self.device,
        )
        
        # 创建 Connector
        self.connector = MooncakestoreConnector(
            host="",
            port=0,
            dev_name="",
            loop=self.loop,
            local_cpu_backend=self.local_cpu_backend,
            lmcache_config=lmcache_config,
        )
        
        # 初始化 chunk metadata（使用不保存元数据的模式以获得更好性能）
        self.connector.init_chunk_meta(lmcache_config, metadata)
        
        print(f"[KV-{self.rank}] MooncakeConnector setup completed")
        
    def create_memory_obj(self, shape, dtype, fmt):
        """创建一个 MemoryObj"""
        return self.local_cpu_backend.allocate(shape, dtype, fmt)
    
    async def async_run(self):
        """异步运行 KV 操作"""
        print(f"[KV-{self.rank}] Worker started")
        
        # KV cache 配置
        kv_shape = (2, 32, 128, 128)  # (kv, num_layers, num_tokens, head_dim)
        dtype = torch.float16
        fmt = MemoryFormat.KV_2LTD
        
        while not self.stop_event.is_set():
            try:
                # 生成 key
                # CacheEngineKey 参数: fmt, model_name, world_size, worker_id, chunk_hash
                key = CacheEngineKey(
                    fmt="KV_2LTD",
                    model_name="test_model",
                    world_size=self.world_size,
                    worker_id=self.rank,
                    chunk_hash=hash(f"chunk_r{self.rank}_i{self.iteration}"),
                )
                
                # 1. Put 操作
                memory_obj = self.create_memory_obj(kv_shape, dtype, fmt)
                if memory_obj is None or memory_obj.tensor is None:
                    print(f"[KV-{self.rank}] Failed to allocate memory")
                    continue
                
                # 填充随机数据
                memory_obj.tensor.copy_(torch.randn(kv_shape, dtype=dtype))
                
                put_start = time.time()
                await self.connector.put(key, memory_obj)
                put_time = (time.time() - put_start) * 1000
                
                data_mb = (memory_obj.tensor.numel() * memory_obj.tensor.element_size()) / (1024 * 1024)
                
                if self.iteration % 10 == 0:
                    print(f"[KV-{self.rank}] Put iteration {self.iteration}: "
                          f"key={key.to_string()[:50]}..., size={data_mb:.2f}MB, "
                          f"time={put_time:.2f}ms")
                
                # 2. 检查是否存在
                exists = await self.connector.exists(key)
                if not exists:
                    print(f"[KV-{self.rank}] Warning: Key not found after put")
                
                # 3. Get 操作（使用 batched_get）
                get_start = time.time()
                results = await self.connector.batched_get([key])
                get_time = (time.time() - get_start) * 1000
                
                if results[0] is None:
                    print(f"[KV-{self.rank}] Get failed for key")
                elif self.iteration % 10 == 0:
                    print(f"[KV-{self.rank}] Get iteration {self.iteration}: "
                          f"time={get_time:.2f}ms")
                    # 释放引用
                    results[0].ref_count_down()
                
                # 释放内存对象
                memory_obj.ref_count_down()
                
                self.iteration += 1
                
                # 短暂休眠
                await asyncio.sleep(10)
                
            except Exception as e:
                print(f"[KV-{self.rank}] Error in iteration {self.iteration}: {e}")
                import traceback
                traceback.print_exc()
                break
        
        print(f"[KV-{self.rank}] Worker stopped after {self.iteration} iterations")
    
    def run(self):
        """线程入口函数"""
        try:
            self.setup_connector()
            
            # 运行异步任务
            self.loop.run_until_complete(self.async_run())
            
        except Exception as e:
            print(f"[KV-{self.rank}] Setup or run failed: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            # 清理
            if self.connector:
                try:
                    self.loop.run_until_complete(self.connector.close())
                except Exception as e:
                    print(f"[KV-{self.rank}] Error closing connector: {e}")
            
            if self.loop:
                self.loop.close()
            
            print(f"[KV-{self.rank}] Cleanup completed")


def setup_distributed():
    """初始化分布式环境"""
    if not dist.is_initialized():
        dist.init_process_group(backend="nccl")
    
    world_size = dist.get_world_size()
    rank = dist.get_rank()
    local_rank = int(os.environ.get('LOCAL_RANK', 0))
    device = f'cuda:{local_rank}'
    
    torch.cuda.set_device(device)
    
    print(f"[Main-{rank}] Distributed setup complete: rank={rank}/{world_size}, device={device}")
    
    return rank, world_size, device


def main():
    """主函数：启动两个工作线程"""
    print("=" * 80)
    print("Mixed All2All and KV Cache Test (with LMCache MooncakeConnector)")
    print("=" * 80)
    
    # 初始化分布式环境
    rank, world_size, device = setup_distributed()
    
    # 创建停止事件
    stop_event = threading.Event()
    
    # 创建工作线程
    all2all_worker = All2AllWorker(rank, world_size, device, stop_event)
    kv_worker = KVWorkerWithConnector(rank, world_size, device, stop_event)
    
    # 启动线程
    all2all_thread = threading.Thread(
        target=all2all_worker.run,
        name=f"All2All-{rank}",
        daemon=False
    )
    
    kv_thread = threading.Thread(
        target=kv_worker.run,
        name=f"KV-{rank}",
        daemon=False
    )
    
    print(f"[Main-{rank}] Starting worker threads...")
    all2all_thread.start()
    kv_thread.start()
    
    # 运行一段时间后停止
    try:
        run_duration = int(os.getenv("RUN_DURATION", "60"))
        print(f"[Main-{rank}] Running for {run_duration} seconds...")
        time.sleep(run_duration)
        
    except KeyboardInterrupt:
        print(f"\n[Main-{rank}] Received interrupt signal")
    
    finally:
        print(f"[Main-{rank}] Stopping workers...")
        stop_event.set()
        
        # 等待线程结束
        all2all_thread.join(timeout=15)
        kv_thread.join(timeout=15)
        
        if all2all_thread.is_alive():
            print(f"[Main-{rank}] Warning: All2All thread did not stop gracefully")
        if kv_thread.is_alive():
            print(f"[Main-{rank}] Warning: KV thread did not stop gracefully")
        
        # 清理分布式环境
        if dist.is_initialized():
            dist.destroy_process_group()
        
        print(f"[Main-{rank}] Test completed")
        print("=" * 80)


if __name__ == "__main__":
    main()
