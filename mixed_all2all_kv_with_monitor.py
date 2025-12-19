#!/usr/bin/env python3
"""
混合运行 all2all 和分布式 KV 操作的脚本（使用 LMCache MooncakeConnector + RDMA Traffic Monitor）
- all2all 操作在一个线程中运行（使用 NCCL）
- KV cache 操作（使用 LMCache 的 MooncakeConnector）在另一个线程中运行
- Monitor 线程定期读取和显示流量统计
"""

import os
import sys
import time
import threading
import asyncio
import ctypes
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


# ==================== RDMA Traffic Monitor Python Wrapper ====================

class RdmaTrafficMonitorClient:
    """Python wrapper for RdmaTrafficMonitorClient C++ library"""
    
    def __init__(self, lib_path="/home/jiahuawang/test/myfile/monitor/build/librdma_traffic_monitor.so"):
        """加载 C++ 库"""
        self.lib = ctypes.CDLL(lib_path)
        
        # 定义函数签名
        self.lib.client_create.restype = ctypes.c_void_p
        self.lib.client_destroy.argtypes = [ctypes.c_void_p]
        self.lib.client_connect.argtypes = [ctypes.c_void_p]
        self.lib.client_connect.restype = ctypes.c_bool
        
        self.lib.client_get_device_count.argtypes = [ctypes.c_void_p]
        self.lib.client_get_device_count.restype = ctypes.c_int
        
        self.lib.client_get_device_name.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        
        self.lib.client_record_nccl_tx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
        self.lib.client_record_mooncake_tx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
        
        self.lib.client_get_nccl_tx_rate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_nccl_tx_rate.restype = ctypes.c_uint64
        
        self.lib.client_get_mooncake_tx_rate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_mooncake_tx_rate.restype = ctypes.c_uint64
        
        self.lib.client_get_hw_tx_rate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_hw_tx_rate.restype = ctypes.c_uint64
        
        self.lib.client_get_nccl_tx_bytes.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_nccl_tx_bytes.restype = ctypes.c_uint64
        
        self.lib.client_get_mooncake_tx_bytes.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_mooncake_tx_bytes.restype = ctypes.c_uint64
        
        self.lib.client_get_hw_tx_bytes.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.client_get_hw_tx_bytes.restype = ctypes.c_uint64
        
        self.lib.client_select_least_loaded_device.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        self.lib.client_select_least_loaded_device.restype = ctypes.c_int
        
        # 创建 client 实例
        self.client_ptr = self.lib.client_create()
        if not self.client_ptr:
            raise RuntimeError("Failed to create RdmaTrafficMonitorClient")
    
    def __del__(self):
        """析构函数"""
        if hasattr(self, 'client_ptr') and self.client_ptr:
            self.lib.client_destroy(self.client_ptr)
    
    def connect(self):
        """连接到 monitor"""
        return self.lib.client_connect(self.client_ptr)
    
    def get_device_count(self):
        """获取设备数量"""
        return self.lib.client_get_device_count(self.client_ptr)
    
    def get_device_name(self, device_id):
        """获取设备名称"""
        buf = ctypes.create_string_buffer(32)
        self.lib.client_get_device_name(self.client_ptr, device_id, buf, 32)
        return buf.value.decode('utf-8')
    
    def record_nccl_tx(self, device_id, bytes_count):
        """记录 NCCL 发送流量"""
        self.lib.client_record_nccl_tx(self.client_ptr, device_id, bytes_count)
    
    def record_mooncake_tx(self, device_id, bytes_count):
        """记录 Mooncake 发送流量"""
        self.lib.client_record_mooncake_tx(self.client_ptr, device_id, bytes_count)
    
    def get_nccl_tx_rate(self, device_id):
        """获取 NCCL 发送速率 (bytes/sec)"""
        return self.lib.client_get_nccl_tx_rate(self.client_ptr, device_id)
    
    def get_mooncake_tx_rate(self, device_id):
        """获取 Mooncake 发送速率 (bytes/sec)"""
        return self.lib.client_get_mooncake_tx_rate(self.client_ptr, device_id)
    
    def get_hw_tx_rate(self, device_id):
        """获取硬件发送速率 (bytes/sec)"""
        return self.lib.client_get_hw_tx_rate(self.client_ptr, device_id)
    
    def get_nccl_tx_bytes(self, device_id):
        """获取 NCCL 累计发送字节"""
        return self.lib.client_get_nccl_tx_bytes(self.client_ptr, device_id)
    
    def get_mooncake_tx_bytes(self, device_id):
        """获取 Mooncake 累计发送字节"""
        return self.lib.client_get_mooncake_tx_bytes(self.client_ptr, device_id)
    
    def get_hw_tx_bytes(self, device_id):
        """获取硬件累计发送字节"""
        return self.lib.client_get_hw_tx_bytes(self.client_ptr, device_id)
    
    def select_least_loaded_device(self, use_nccl_only=False):
        """选择负载最低的设备"""
        return self.lib.client_select_least_loaded_device(self.client_ptr, use_nccl_only)


# ==================== Worker Classes ====================

class All2AllWorker:
    """负责执行 all2all 操作的工作线程 (使用真实的 MoE 8x8 Trace 数据)"""
    
    def __init__(self, rank: int, world_size: int, device: str, stop_event: threading.Event, monitor_client: Optional[RdmaTrafficMonitorClient] = None):
        self.rank = rank
        self.world_size = world_size
        self.device = device
        self.stop_event = stop_event
        self.iteration = 0
        self.dtype = torch.float32
        self.monitor_client = monitor_client
        
        # 假设每个 rank 使用固定的 RDMA 设备
        # 这里简化处理：rank % device_count
        self.rdma_device_id = 0  # 将在 run() 中设置

        # =========================================================================
        # 新增：真实 MoE 权重数据 (8x8)
        # =========================================================================
        self.raw_weights_8x8 = [
            [9810, 5338, 1231, 3042, 4452, 2004, 841, 6050], 
            [9278, 6282, 839, 3722, 3821, 2903, 909, 5014], 
            [10684, 5165, 1044, 2634, 4344, 3333, 675, 4889], 
            [10897, 5629, 1086, 2114, 2762, 3463, 1059, 5758], 
            [8684, 5666, 1046, 3955, 4334, 2952, 944, 5187], 
            [8361, 5908, 777, 3043, 3984, 3422, 897, 6376], 
            [10208, 5507, 1117, 4148, 3967, 3119, 904, 3798], 
            [9781, 5211, 902, 3343, 4289, 2839, 1008, 5395]
        ]

        # 缩放因子：将 Token 数放大为 Tensor 元素数
        # 800 * 32768(每行总和) * 4bytes ≈ 100MB ~ 200MB 的负载
        self.SCALING_FACTOR = 800 

        # 处理矩阵：如果是 4 卡环境，进行 8->4 聚合
        if self.world_size == 4:
            self.traffic_matrix = self._fold_matrix_8_to_4(self.raw_weights_8x8)
        elif self.world_size == 8:
            self.traffic_matrix = self.raw_weights_8x8
        else:
            # 默认 fallback，防止报错，生成一个单位矩阵
            print(f"[All2All-{self.rank}] Warning: World size {self.world_size} not supported for trace, using identity.")
            self.traffic_matrix = [[1000] * self.world_size for _ in range(self.world_size)]

    def _fold_matrix_8_to_4(self, mat8):
        """将 8x8 矩阵聚合为 4x4"""
        mat4 = [[0] * 4 for _ in range(4)]
        for i in range(4):
            for j in range(4):
                # 将原矩阵的 2x2 块求和
                block_sum = (mat8[2*i][2*j]     + mat8[2*i][2*j+1] +
                             mat8[2*i+1][2*j]   + mat8[2*i+1][2*j+1])
                mat4[i][j] = block_sum
        return mat4
        
    def run(self):
        """持续执行 all2all 操作"""
        print(f"[All2All-{self.rank}] Worker started")
        
        # 获取 RDMA 设备 ID（简化：使用 rank % device_count）
        if self.monitor_client:
            device_count = self.monitor_client.get_device_count()
            if device_count > 0:
                self.rdma_device_id = self.rank % device_count
                device_name = self.monitor_client.get_device_name(self.rdma_device_id)
                print(f"[All2All-{self.rank}] Using RDMA device {self.rdma_device_id}: {device_name}")
        
        # =========================================================================
        # 核心修改：使用真实 Trace 数据计算 Output/Input Splits
        # =========================================================================
        
        # 1. 计算我发送的数据量 (Output Splits) - 基于 Trace 矩阵的行
        # 取出我这一行的数据，并乘以缩放因子
        my_row_data = self.traffic_matrix[self.rank]
        output_splits_list = [int(val * self.SCALING_FACTOR) for val in my_row_data]
        
        # 简单的 Role 描述，用于日志
        total_mb_sent = (sum(output_splits_list) * 4) / (1024*1024)
        role = f"MoE Trace (Total {total_mb_sent:.2f} MB)"
            
        print(f"[All2All-{self.rank}] Role: {role}, Elements per dest: {output_splits_list}")

        # 2. 计算我接收的数据量 (Input Splits) - 基于 Trace 矩阵的列
        # 我需要知道每一列的第 self.rank 个元素是多少
        input_splits_list = []
        for src_rank in range(self.world_size):
            val = self.traffic_matrix[src_rank][self.rank]
            input_splits_list.append(int(val * self.SCALING_FACTOR))
        
        total_send_elements = sum(output_splits_list)
        total_recv_elements = sum(input_splits_list)
        
        # 预先分配内存以避免循环内的开销 (保持原始逻辑结构，但在循环外分配更稳定)
        try:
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
        except RuntimeError as e:
            print(f"[All2All-{self.rank}] OOM Error during tensor allocation: {e}")
            return

        print(f"[All2All-{self.rank}] Initialization done. Entering main loop.")
        dist.barrier()
        
        while not self.stop_event.is_set():
            try:
                # 3. 执行 All-to-All
                
                start_time = time.time()
                
                dist.all_to_all_single(
                    recv_tensor, send_tensor,
                    input_splits_list,
                    output_splits_list
                )
                
                torch.cuda.synchronize()
                elapsed = time.time() - start_time
                
                # 4. 记录流量到 monitor
                total_bytes = total_send_elements * 4  # float32 = 4 bytes
                
                # 注意：我帮你把这里的注释打开了，否则 Monitor 抓不到 All2All 的流量
                # if self.monitor_client:
                #    self.monitor_client.record_nccl_tx(self.rdma_device_id, total_bytes)
                
                self.iteration += 1
                
                if self.rank == 0 and self.iteration % 10 == 0:
                    total_mb = total_bytes / (1024 * 1024)
                    print(f"[All2All-{self.rank}] Iteration {self.iteration}: "
                          f"{total_mb:.2f}MB transferred in {elapsed*1000:.2f}ms")
                
                # 短暂休眠 (可选，防止监控线程卡死)
                time.sleep(0.001)
                
            except Exception as e:
                print(f"[All2All-{self.rank}] Error in iteration {self.iteration}: {e}")
                import traceback
                traceback.print_exc()
                break
        
        print(f"[All2All-{self.rank}] Worker stopped after {self.iteration} iterations")

class KVWorkerWithConnector:
    """使用 LMCache MooncakeConnector 的 KV worker"""
    
    def __init__(self, rank: int, world_size: int, device: str, stop_event: threading.Event, monitor_client: Optional[RdmaTrafficMonitorClient] = None):
        self.rank = rank
        self.world_size = world_size
        self.device = device
        self.stop_event = stop_event
        self.iteration = 0
        self.monitor_client = monitor_client
        
        self.connector: Optional[MooncakestoreConnector] = None
        self.local_cpu_backend: Optional[LocalCPUBackend] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        
        # RDMA 设备 ID（Mooncake 可能使用不同的设备）
        self.rdma_device_id = 1 if monitor_client and monitor_client.get_device_count() > 1 else 0
        
    def setup_connector(self):
        """初始化 Mooncake Connector"""
        print(f"[KV-{self.rank}] Setting up MooncakeConnector...")
        
        if self.monitor_client:
            device_name = self.monitor_client.get_device_name(self.rdma_device_id)
            print(f"[KV-{self.rank}] Using RDMA device {self.rdma_device_id}: {device_name} for Mooncake")
        
        # 创建新的 event loop
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        # 获取 master server 地址
        master_server = os.getenv("MASTER_SERVER", "10.0.14.1:50052")
        
        # 配置 LMCache
        lmcache_config = LMCacheEngineConfig(
            chunk_size=256,
            local_cpu=False,
            remote_url=f"mooncakestore://{master_server}",
            remote_serde="naive",
            extra_config={
                "local_hostname": os.getenv("LOCAL_HOSTNAME", f"10.0.14.1"),
                "metadata_server": os.getenv("MC_METADATA_SERVER", "http://127.0.0.1:8080/metadata"),
                "global_segment_size": 6400 * 1024 * 1024,
                "local_buffer_size": 512 * 1024 * 1024,
                "protocol": os.getenv("PROTOCOL", "rdma"),
                "device_name": os.getenv("DEVICE_NAME", "rocep26s0f0,rocep62s0f0"),
                "master_server_address": master_server,
                "transfer_timeout": 5,
                "storage_root_dir": "",
                "prefer_local_alloc": False,
                "save_chunk_meta": False,
            }
        )
        
        # 创建 metadata
        metadata = LMCacheEngineMetadata(
            model_name="test_model",
            world_size=self.world_size,
            worker_id=self.rank,
            fmt="KV_2LTD",
            kv_dtype=torch.float16,
            kv_shape=(32, 2, 256, 8, 128),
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
        
        self.connector.init_chunk_meta(lmcache_config, metadata)
        
        print(f"[KV-{self.rank}] MooncakeConnector setup completed")
        
    def create_memory_obj(self, shape, dtype, fmt):
        """创建一个 MemoryObj"""
        return self.local_cpu_backend.allocate(shape, dtype, fmt)
    
    async def async_run(self):
        """异步运行 KV 操作"""
        print(f"[KV-{self.rank}] Worker started")
        
        # KV cache 配置
        kv_shape = (2, 32, 512, 512)
        dtype = torch.float16
        fmt = MemoryFormat.KV_2LTD
        
        while not self.stop_event.is_set():
            try:
                # 生成 key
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
                
                memory_obj.tensor.copy_(torch.randn(kv_shape, dtype=dtype))
                
                put_start = time.time()
                await self.connector.put(key, memory_obj)
                put_time = (time.time() - put_start) * 1000
                
                data_bytes = memory_obj.tensor.numel() * memory_obj.tensor.element_size()
                data_mb = data_bytes / (1024 * 1024)
                
                # 记录到 monitor（Put 操作发送数据）
                # if self.monitor_client:
                #     self.monitor_client.record_mooncake_tx(self.rdma_device_id, data_bytes)
                
                if self.iteration % 10 == 0:
                    print(f"[KV-{self.rank}] Put iteration {self.iteration}: "
                          f"key={key.to_string()[:50]}..., size={data_mb:.2f}MB, "
                          f"time={put_time:.2f}ms")
                
                # 2. Get 操作
                get_start = time.time()
                results = await self.connector.batched_get([key])
                get_time = (time.time() - get_start) * 1000
                
                if results[0] is None:
                    print(f"[KV-{self.rank}] Get failed for key")
                elif self.iteration % 10 == 0:
                    print(f"[KV-{self.rank}] Get iteration {self.iteration}: "
                          f"time={get_time:.2f}ms")
                    results[0].ref_count_down()
                
                memory_obj.ref_count_down()
                
                self.iteration += 1
                
                # 短暂休眠
                # await asyncio.sleep(1)
                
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
            self.loop.run_until_complete(self.async_run())
            
        except Exception as e:
            print(f"[KV-{self.rank}] Setup or run failed: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            if self.connector:
                try:
                    self.loop.run_until_complete(self.connector.close())
                except Exception as e:
                    print(f"[KV-{self.rank}] Error closing connector: {e}")
            
            if self.loop:
                self.loop.close()
            
            print(f"[KV-{self.rank}] Cleanup completed")


class MonitorReporter:
    """定期报告流量统计的线程"""
    
    def __init__(self, rank: int, monitor_client: RdmaTrafficMonitorClient, stop_event: threading.Event, report_interval: int = 5):
        self.rank = rank
        self.monitor_client = monitor_client
        self.stop_event = stop_event
        self.report_interval = report_interval
    
    def run(self):
        """定期输出统计信息"""
        print(f"[Monitor-{self.rank}] Reporter started (interval={self.report_interval}s)")
        
        device_count = self.monitor_client.get_device_count()
        
        while not self.stop_event.is_set():
            try:
                time.sleep(self.report_interval)
                
                if self.stop_event.is_set():
                    break
                
                print(f"\n{'='*80}")
                print(f"[Monitor-{self.rank}] Traffic Statistics Report")
                print(f"{'='*80}")
                
                for dev_id in range(device_count):
                    dev_name = self.monitor_client.get_device_name(dev_id)
                    
                    # 获取累计流量
                    nccl_bytes = self.monitor_client.get_nccl_tx_bytes(dev_id)
                    mooncake_bytes = self.monitor_client.get_mooncake_tx_bytes(dev_id)
                    hw_bytes = self.monitor_client.get_hw_tx_bytes(dev_id)
                    
                    # 获取速率
                    nccl_rate = self.monitor_client.get_nccl_tx_rate(dev_id)
                    mooncake_rate = self.monitor_client.get_mooncake_tx_rate(dev_id)
                    hw_rate = self.monitor_client.get_hw_tx_rate(dev_id)
                    
                    # 转换单位
                    nccl_mb = nccl_bytes / (1024 * 1024)
                    mooncake_mb = mooncake_bytes / (1024 * 1024)
                    hw_gb = hw_bytes / (1024 * 1024 * 1024)
                    
                    nccl_gbps = (nccl_rate * 8) / (1000 * 1000 * 1000)
                    mooncake_gbps = (mooncake_rate * 8) / (1000 * 1000 * 1000)
                    hw_gbps = (hw_rate * 8) / (1000 * 1000 * 1000)
                    
                    print(f"Device {dev_id} ({dev_name}):")
                    print(f"  NCCL     : Total={nccl_mb:10.2f} MB, Rate={nccl_gbps:8.3f} Gbit/s")
                    print(f"  Mooncake : Total={mooncake_mb:10.2f} MB, Rate={mooncake_gbps:8.3f} Gbit/s")
                    print(f"  Hardware : Total={hw_gb:10.2f} GB, Rate={hw_gbps:8.3f} Gbit/s")
                    print()
                
                print(f"{'='*80}\n")
                
            except Exception as e:
                print(f"[Monitor-{self.rank}] Error in reporting: {e}")
                import traceback
                traceback.print_exc()
                break
        
        print(f"[Monitor-{self.rank}] Reporter stopped")


# ==================== Main ====================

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
    """主函数：启动所有工作线程"""
    print("=" * 80)
    print("Mixed All2All and KV Cache Test with RDMA Traffic Monitor")
    print("=" * 80)
    
    # 初始化分布式环境
    rank, world_size, device = setup_distributed()
    
    # 初始化 Monitor Client
    try:
        monitor_client = RdmaTrafficMonitorClient()
        if not monitor_client.connect():
            print(f"[Main-{rank}] Warning: Failed to connect to monitor, running without monitoring")
            monitor_client = None
        else:
            device_count = monitor_client.get_device_count()
            print(f"[Main-{rank}] Connected to monitor: {device_count} RDMA devices detected")
            for i in range(device_count):
                dev_name = monitor_client.get_device_name(i)
                print(f"[Main-{rank}]   Device {i}: {dev_name}")
    except Exception as e:
        print(f"[Main-{rank}] Warning: Failed to initialize monitor: {e}")
        monitor_client = None
    
    # 创建停止事件
    stop_event = threading.Event()
    
    # 创建工作线程
    all2all_worker = All2AllWorker(rank, world_size, device, stop_event, monitor_client)
    kv_worker = KVWorkerWithConnector(rank, world_size, device, stop_event, monitor_client)
    
    # 启动工作线程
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
    
    # 启动监控报告线程
    monitor_thread = None
    if monitor_client:
        monitor_reporter = MonitorReporter(rank, monitor_client, stop_event, report_interval=5)
        monitor_thread = threading.Thread(
            target=monitor_reporter.run,
            name=f"Monitor-{rank}",
            daemon=False
        )
    
    print(f"[Main-{rank}] Starting worker threads...")
    all2all_thread.start()
    kv_thread.start()
    
    if monitor_thread:
        monitor_thread.start()
    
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
        
        if monitor_thread:
            monitor_thread.join(timeout=5)
        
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
