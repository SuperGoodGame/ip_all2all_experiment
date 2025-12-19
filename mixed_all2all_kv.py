#!/usr/bin/env python3
"""
混合运行 all2all 和分布式 KV 操作的脚本
- all2all 操作在一个线程中运行
- KV cache 操作（使用 Mooncake）在另一个线程中运行
"""

import os
import sys
import time
import threading
import json
from typing import Optional

import torch
import torch.distributed as dist

# 添加 Mooncake 到路径
sys.path.insert(0, '/home/jiahuawang/test/Mooncake/mooncake-wheel')

try:
    from mooncake.store import MooncakeDistributedStore, ReplicateConfig
except ImportError as e:
    print(f"Failed to import mooncake.store: {e}")
    print("Please ensure Mooncake is properly installed")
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
                        low=50 * 1024 * 1024,   # 50MB
                        high=100 * 1024 * 1024,  # 100MB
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
                
                if self.rank == 0 and self.iteration % 5 == 0:
                    total_mb = (total_send_elements * 4) / (1024 * 1024)  # float32 = 4 bytes
                    print(f"[All2All-{self.rank}] Iteration {self.iteration}: "
                          f"{total_mb:.2f}MB transferred in {elapsed*1000:.2f}ms")
                
                # 短暂休眠，避免过度占用资源
                time.sleep(0.5)
                
            except Exception as e:
                print(f"[All2All-{self.rank}] Error in iteration {self.iteration}: {e}")
                break
        
        print(f"[All2All-{self.rank}] Worker stopped after {self.iteration} iterations")


class KVWorker:
    """负责执行 KV cache 操作的工作线程（使用 Mooncake）"""
    
    def __init__(self, rank: int, world_size: int, device: str, stop_event: threading.Event):
        self.rank = rank
        self.world_size = world_size
        self.device = device
        self.stop_event = stop_event
        self.iteration = 0
        self.store: Optional[MooncakeDistributedStore] = None
        self.replica_config: Optional[ReplicateConfig] = None
        
    def setup_store(self):
        """初始化 Mooncake store"""
        print(f"[KV-{self.rank}] Setting up Mooncake store...")
        
        # 从环境变量读取配置
        protocol = os.getenv("PROTOCOL", "tcp")
        device_name = os.getenv("DEVICE_NAME", "")
        local_hostname = os.getenv("LOCAL_HOSTNAME", f"localhost:{12300 + self.rank}")
        metadata_server = os.getenv("MC_METADATA_SERVER", "http://127.0.0.1:8080/metadata")
        master_server_address = os.getenv("MASTER_SERVER", "127.0.0.1:50051")
        
        global_segment_size = 3200 * 1024 * 1024  # 3200 MB
        local_buffer_size = 512 * 1024 * 1024     # 512 MB
        
        self.store = MooncakeDistributedStore()
        
        retcode = self.store.setup(
            local_hostname,
            metadata_server,
            global_segment_size,
            local_buffer_size,
            protocol,
            device_name,
            master_server_address
        )
        
        if retcode != 0:
            raise RuntimeError(f"Failed to setup Mooncake store. Return code: {retcode}")
        
        # 配置副本策略
        self.replica_config = ReplicateConfig()
        self.replica_config.replica_num = 1
        
        print(f"[KV-{self.rank}] Mooncake store setup completed")
        print(f"[KV-{self.rank}] Hostname: {self.store.get_hostname()}")
    
    def run(self):
        """持续执行 KV put/get 操作"""
        try:
            self.setup_store()
        except Exception as e:
            print(f"[KV-{self.rank}] Failed to setup store: {e}")
            return
        
        print(f"[KV-{self.rank}] Worker started")
        
        # KV cache 的数据大小配置
        num_layers = 32
        num_tokens = 128
        hidden_dim = 4096
        kv_shape = (2, num_layers, num_tokens, hidden_dim)
        
        while not self.stop_event.is_set():
            try:
                # 生成 KV cache key
                key = f"kv_rank{self.rank}_iter{self.iteration}_seq{self.iteration % 10}"
                
                # 1. Put 操作：创建并存储 KV cache
                kv_data = torch.randn(kv_shape, dtype=torch.float16)
                kv_bytes = kv_data.numpy().tobytes()
                
                put_start = time.time()
                result = self.store.put(key, kv_bytes)
                put_time = (time.time() - put_start) * 1000
                
                if result != 0:
                    print(f"[KV-{self.rank}] Put failed for key {key}, error code: {result}")
                else:
                    data_mb = len(kv_bytes) / (1024 * 1024)
                    if self.iteration % 5 == 0:
                        print(f"[KV-{self.rank}] Put iteration {self.iteration}: "
                              f"key={key}, size={data_mb:.2f}MB, time={put_time:.2f}ms")
                
                # 2. 验证存在性
                exists = self.store.is_exist(key)
                if exists != 1:
                    print(f"[KV-{self.rank}] Warning: Key {key} not found after put")
                
                # 3. Get 操作：读取 KV cache
                get_start = time.time()
                retrieved_data = self.store.get(key)
                get_time = (time.time() - get_start) * 1000
                
                if retrieved_data == b"":
                    print(f"[KV-{self.rank}] Get failed for key {key}")
                else:
                    if len(retrieved_data) != len(kv_bytes):
                        print(f"[KV-{self.rank}] Size mismatch: expected {len(kv_bytes)}, "
                              f"got {len(retrieved_data)}")
                    elif self.iteration % 5 == 0:
                        print(f"[KV-{self.rank}] Get iteration {self.iteration}: "
                              f"key={key}, time={get_time:.2f}ms")
                
                self.iteration += 1
                
                # 周期性清理旧的 keys
                if self.iteration % 20 == 0:
                    old_key = f"kv_rank{self.rank}_iter{self.iteration - 20}_seq{(self.iteration - 20) % 10}"
                    time.sleep(5)  # 等待 lease 过期
                    self.store.remove(old_key)
                
                # 短暂休眠
                time.sleep(0.5)
                
            except Exception as e:
                print(f"[KV-{self.rank}] Error in iteration {self.iteration}: {e}")
                import traceback
                traceback.print_exc()
                break
        
        # 清理
        if self.store:
            self.store.close()
            print(f"[KV-{self.rank}] Store closed")
        
        print(f"[KV-{self.rank}] Worker stopped after {self.iteration} iterations")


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
    print("Mixed All2All and Distributed KV Cache Test")
    print("=" * 80)
    
    # 初始化分布式环境
    rank, world_size, device = setup_distributed()
    
    # 创建停止事件
    stop_event = threading.Event()
    
    # 创建工作线程
    all2all_worker = All2AllWorker(rank, world_size, device, stop_event)
    kv_worker = KVWorker(rank, world_size, device, stop_event)
    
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
        # 运行 60 秒
        run_duration = int(os.getenv("RUN_DURATION", "60"))
        print(f"[Main-{rank}] Running for {run_duration} seconds...")
        time.sleep(run_duration)
        
    except KeyboardInterrupt:
        print(f"\n[Main-{rank}] Received interrupt signal")
    
    finally:
        print(f"[Main-{rank}] Stopping workers...")
        stop_event.set()
        
        # 等待线程结束
        all2all_thread.join(timeout=10)
        kv_thread.join(timeout=10)
        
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
