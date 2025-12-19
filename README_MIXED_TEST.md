# All2All 与分布式 KV Cache 混合测试

这个项目提供了两个版本的混合测试脚本，可以在两个线程中分别运行 All2All 通信和分布式 KV Cache 操作。

## 文件说明

1. **mixed_all2all_kv.py** - 使用 Mooncake 原生接口的版本
   - 直接使用 `mooncake.store.MooncakeDistributedStore`
   - 适合简单的 KV 操作测试

2. **mixed_all2all_kv_connector.py** - 使用 LMCache MooncakeConnector 的版本
   - 使用 LMCache 封装的 `MooncakestoreConnector`
   - 支持更高级的内存管理和元数据处理
   - 推荐用于生产环境

3. **run_mixed_test.sh** - 启动脚本
   - 配置环境变量并启动测试

## 环境准备

### 1. 启动 Mooncake Master 服务器

```bash
# 在一个终端中启动 master server
cd /home/jiahuawang/test/Mooncake
./build/mooncake-transfer-engine/bin/mooncake_master_server \
    --metadata_server http://127.0.0.1:8080/metadata
```

### 2. 设置环境变量

```bash
# 协议类型（tcp 或 rdma）
export PROTOCOL="rdma"

# 网络设备名称（对于 tcp 可以为空）
export DEVICE_NAME=""

# Metadata 服务器地址
export MC_METADATA_SERVER="http://127.0.0.1:8080/metadata"

# Master 服务器地址
export MASTER_SERVER="127.0.0.1:50051"

# 测试运行时长（秒）
export RUN_DURATION="60"

# GPU 数量
export NUM_GPUS="2"
```

## 使用方法

### 方法 1: 使用启动脚本（推荐）

```bash
cd /home/jiahuawang/test/myfile/all_to_all

# 使用默认配置运行
./run_mixed_test.sh

# 或者自定义参数
NUM_GPUS=4 RUN_DURATION=120 ./run_mixed_test.sh
```

### 方法 2: 直接使用 torchrun

#### 运行原生 Mooncake 版本

```bash
torchrun \
    --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=localhost \
    --master_port=29500 \
    mixed_all2all_kv.py
```

#### 运行 LMCache Connector 版本

```bash
torchrun \
    --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=localhost \
    --master_port=29500 \
    mixed_all2all_kv_connector.py
```

## 工作原理

### 线程架构

```
Main Process (Rank 0, 1, ...)
├── All2All Thread
│   └── 持续执行 torch.distributed.all_to_all_single()
│       - 随机生成 traffic matrix
│       - 在 GPU 间传输张量数据
│       - 统计吞吐量和延迟
│
└── KV Cache Thread
    └── 持续执行 Mooncake KV 操作
        - Put: 存储 KV cache 数据
        - Get: 读取 KV cache 数据
        - Remove: 清理过期数据
        - 统计操作延迟
```

### All2All Worker

- **数据大小**: 50-100 MB per rank per iteration (可调)
- **操作频率**: 每次迭代后休眠 0.5 秒
- **统计信息**: 每 5 次迭代输出一次统计（吞吐量、延迟）

### KV Worker

#### 原生版本 (mixed_all2all_kv.py)
- **数据格式**: 
  - Shape: (2, 32, 128, 4096) - KV, layers, tokens, hidden_dim
  - Dtype: float16
  - Size: ~32 MB per KV cache
- **操作序列**: Put → Exists Check → Get → 定期清理
- **统计信息**: Put/Get 延迟

#### Connector 版本 (mixed_all2all_kv_connector.py)
- **使用 LMCache 的内存管理**:
  - `LocalCPUBackend` 用于内存分配
  - `MemoryObj` 用于数据封装
  - 自动引用计数管理
- **支持批量操作**: 使用 `batched_get()`
- **元数据管理**: 自动处理数据格式转换

## 配置调优

### LMCache 配置说明（重要！）

#### Connector 版本的正确配置格式

```python
lmcache_config = LMCacheEngineConfig(
    chunk_size=256,
    local_cpu=False,
    remote_url="mooncakestore://127.0.0.1:50051",  # ✅ 正确格式
    remote_serde="naive",
    extra_config={
        "local_hostname": "localhost:12345",
        "metadata_server": "http://127.0.0.1:8080/metadata",
        "protocol": "tcp",  # 或 "rdma"
        "device_name": "",  # TCP 模式可为空
        "master_server_address": "127.0.0.1:50051",  # 必须与 remote_url 一致
        "global_segment_size": 3200 * 1024 * 1024,
        "local_buffer_size": 512 * 1024 * 1024,
        "transfer_timeout": 5,
        "save_chunk_meta": False,  # ✅ False 可获得更好性能
    }
)
```

**常见错误**：
- ❌ `remote_connector="mooncakestore"` - 这个参数不存在！
- ❌ `remote=True` - 应该用 `remote_url`
- ✅ `remote_url="mooncakestore://host:port"` - 正确格式

参考 `example_mooncake_config.yaml` 查看完整配置示例。

### 调整 All2All 负载

在 `All2AllWorker.__init__()` 中修改:

```python
# 减小数据量
traffic_matrix = torch.randint(
    low=10 * 1024 * 1024,   # 10MB
    high=30 * 1024 * 1024,  # 30MB
    ...
)

# 调整休眠时间（增加频率）
time.sleep(0.1)  # 从 0.5 改为 0.1
```

### 调整 KV Cache 负载

```python
# 修改 KV shape
kv_shape = (2, 16, 64, 2048)  # 减小层数、token 数或维度

# 调整操作频率
time.sleep(0.1)  # 增加操作频率
```

### Mooncake 配置

#### LMCache 配置格式（Connector 版本）

正确的配置格式：

```python
lmcache_config = LMCacheEngineConfig(
    chunk_size=256,
    local_cpu=False,
    remote_url="mooncakestore://127.0.0.1:50051",  # 注意格式！
    remote_serde="naive",
    extra_config={
        "local_hostname": "localhost:12345",
        "metadata_server": "http://127.0.0.1:8080/metadata",
        "protocol": "tcp",
        "device_name": "",
        "master_server_address": "127.0.0.1:50051",
        "global_segment_size": 6400 * 1024 * 1024,  # 增大到 6400 MB
        "local_buffer_size": 1024 * 1024 * 1024,    # 增大到 1024 MB
        "transfer_timeout": 10,                      # 增加超时时间
        "save_chunk_meta": False,                    # 不保存元数据（更好性能）
    }
)
```

**重要提示**：
- ✅ 使用 `remote_url="mooncakestore://host:port"` 
- ❌ 不要使用 `remote_connector="mooncakestore"` 和 `remote=True`
- `save_chunk_meta: False` 可以获得更好的性能（使用零拷贝）

## 监控和日志

### 查看实时日志

```bash
# 查看最新的日志文件
tail -f mixed_test_logs/mixed_test_*.log
```

### 日志格式

```
[All2All-0] Iteration 10: 150.00MB transferred in 25.30ms
[KV-0] Put iteration 10: key=kv_rank0_iter10_seq0, size=32.00MB, time=12.50ms
[KV-0] Get iteration 10: time=8.20ms
```

### 监控指标

- **All2All**:
  - 吞吐量 (MB/s)
  - 单次操作延迟 (ms)
  - 总传输数据量

- **KV Cache**:
  - Put 延迟 (ms)
  - Get 延迟 (ms)
  - 操作成功率

## 常见问题

### 1. Mooncake 连接失败

**问题**: `Failed to setup Mooncake store`

**解决**:
- 确保 Mooncake master server 正在运行
- 检查 `MASTER_SERVER` 环境变量是否正确
- 查看 master server 日志

### 2. All2All 超时

**问题**: All2All 操作卡住

**解决**:
- 检查 NCCL 配置
- 确保所有 GPU 可用
- 减小数据传输量

### 3. 内存不足

**问题**: CUDA out of memory

**解决**:
- 减小 KV shape
- 减小 traffic matrix 大小
- 增加休眠时间，降低操作频率

### 4. 端口冲突

**问题**: `Address already in use`

**解决**:
```bash
# 更换 torchrun master_port
--master_port=29501

# 更换 Mooncake 端口范围
# 每个 rank 会自动选择 12300-14300 之间的端口
```

## 性能优化建议

1. **使用 RDMA**: 如果硬件支持，设置 `PROTOCOL=rdma` 和相应的 `DEVICE_NAME`
2. **调整 buffer 大小**: 根据可用内存增大 `local_buffer_size` 和 `global_segment_size`
3. **批量操作**: 在 Connector 版本中使用 `batched_get()` 可以提高效率
4. **减少同步**: 降低 `dist.barrier()` 的使用频率
5. **NUMA 优化**: 绑定进程到特定 NUMA 节点

## 进一步开发

### 添加性能统计

```python
class PerformanceMonitor:
    def __init__(self):
        self.all2all_latencies = []
        self.kv_put_latencies = []
        self.kv_get_latencies = []
    
    def report(self):
        # 计算平均值、P50、P99 等
        pass
```

### 支持更多操作模式

- 读多写少模式
- 批量操作模式
- 自适应负载调整

### 集成监控系统

- Prometheus metrics
- Grafana dashboard
- 分布式追踪

## 参考资料

- [Mooncake 文档](https://github.com/kvcache-ai/Mooncake)
- [LMCache 文档](https://github.com/LMCache/LMCache)
- [PyTorch Distributed 文档](https://pytorch.org/docs/stable/distributed.html)
