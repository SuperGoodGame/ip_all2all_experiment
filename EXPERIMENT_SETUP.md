# 实验配置说明 (Experiment Setup)

## 1. 测试环境 (Test Environment)

### 硬件配置
- **RDMA网卡**: 4个InfiniBand设备
  - Device 0: `rocep62s0f1`
  - Device 1: `rocep26s0f0`
  - Device 2: `rocep62s0f0`
  - Device 3: `rocep26s0f1`
- **GPU**: NVIDIA/AMD GPU with CUDA support
- **网络**: RoCE (RDMA over Converged Ethernet)

### 软件配置
- **分布式框架**: PyTorch Distributed (NCCL backend)
- **KV缓存**: LMCache with Mooncake Store
- **监控工具**: RDMA Traffic Monitor (自研)

---

## 2. All2All 通信配置

### 数据量设置
```python
# Traffic Matrix: 随机生成的流量矩阵
traffic_matrix = torch.randint(
    low=30 * 1024 * 1024,   # 最小: 30 MB
    high=60 * 1024 * 1024,  # 最大: 60 MB
    size=(world_size, world_size)
)
```

### 单次All2All传输量
- **每个rank发送**: 30-60 MB × world_size (随机)
- **数据类型**: `torch.float32` (4 bytes per element)
- **示例** (world_size=2):
  - Rank 0 → Rank 1: ~45 MB (平均)
  - Rank 1 → Rank 0: ~45 MB (平均)
  - **总传输量**: ~90 MB per iteration

### 操作频率
- **迭代间隔**: 持续运行,无额外休眠
- **同步方式**: `dist.barrier()` + `torch.cuda.synchronize()`
- **预估吞吐**: 每次all2all耗时取决于网络带宽和延迟

---

## 3. KV Cache 操作配置

### KV数据规格
```python
kv_shape = (2, 32, 512, 512)  # (layers, heads, seq_len, hidden_dim)
dtype = torch.float16           # 2 bytes per element
```

### 单次KV传输量
- **数据大小计算**:
  ```
  elements = 2 × 32 × 512 × 512 = 16,777,216
  bytes = 16,777,216 × 2 = 33,554,432 bytes
  size = 33,554,432 / (1024²) = 32 MB
  ```
- **每次迭代**:
  - **PUT操作**: 发送 32 MB
  - **GET操作**: 接收 32 MB
  - **总计**: 64 MB per iteration

### LMCache/Mooncake配置
```python
# Mooncake Store 配置
global_segment_size = 3200 MB     # 全局segment大小
local_buffer_size = 512 MB        # 本地缓冲区
protocol = "rdma"                 # 传输协议
chunk_size = 256                  # LMCache chunk大小
```

### 操作频率
- **迭代间隔**: 1 秒 (`await asyncio.sleep(1)`)
- **预估吞吐**: 64 MB/s per rank (稳态)

---

## 4. 实验运行参数

### 默认运行时长
```bash
RUN_DURATION=60  # 默认60秒
```

### 建议配置 (用于汇报)
```bash
# 短测试 (快速验证)
export RUN_DURATION=60    # 1分钟

# 标准测试 (性能评估)
export RUN_DURATION=100   # 100秒 ⭐ 推荐

# 长时间测试 (稳定性测试)
export RUN_DURATION=300   # 5分钟
```

### 运行命令示例
```bash
# 设置运行时长为100秒
export RUN_DURATION=100

# 启动2个进程的分布式测试
torchrun --nproc_per_node=2 \
         --nnodes=1 \
         --node_rank=0 \
         --master_addr=localhost \
         --master_port=29500 \
         mixed_all2all_kv_with_monitor.py
```

---

## 5. 测试场景配置

### doubleNIC_baseline (双网卡基线)
```bash
# NCCL使用两个网卡
export NCCL_IB_HCA=rocep62s0f1,rocep26s0f0
export NCCL_SOCKET_IFNAME=eno1,enp97s0f0np0

# Mooncake自动选择设备
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"
```
- **特点**: NCCL和Mooncake都使用两个网卡,无负载均衡

### doubleNIC_balance (双网卡+自动均衡)
```bash
# NCCL使用两个网卡
export NCCL_IB_HCA=rocep62s0f1,rocep26s0f0

# Mooncake启用monitor负载均衡
# (在rdma_transport.cpp中根据monitor动态选择设备)
```
- **特点**: Mooncake根据NCCL流量动态选择负载较低的网卡

### singleNIC_baseline (单网卡极度不均衡)
```bash
# NCCL只使用一个网卡
export NCCL_IB_HCA=rocep62s0f1
export NCCL_SOCKET_IFNAME=eno1

# Mooncake使用两个网卡
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"
```
- **特点**: 模拟极度不均衡场景,NCCL独占一个网卡

### singleNIC_balance (单网卡+自动均衡)
```bash
# NCCL只使用一个网卡
export NCCL_IB_HCA=rocep62s0f1

# Mooncake启用monitor负载均衡
```
- **特点**: Mooncake避开NCCL占用的网卡,使用负载低的网卡

---

## 6. 性能指标统计

### 数据采集
- **跳过前10次操作** (warm-up阶段,包含连接建立开销)
- **统计指标**:
  - Mean Latency (平均延迟)
  - Median Latency (中位数延迟)
  - P95/P99 Latency (尾延迟)
  - Standard Deviation (标准差)
  - Throughput (吞吐量)

### 监控数据
- **NCCL流量**: All2All操作的累计发送字节数
- **Mooncake流量**: KV Cache操作的累计发送字节数
- **硬件计数器**: 从RDMA网卡读取的实际传输字节数

---

## 7. 预期数据量 (100秒运行)

### All2All (假设world_size=2, 无延迟持续运行)
- **单次迭代**: ~90 MB
- **迭代次数**: 取决于网络延迟,假设 ~10次/秒
- **100秒总量**: 90 MB × 10 × 100 = **~90 GB**

### KV Cache
- **单次迭代**: 64 MB (PUT 32MB + GET 32MB)
- **迭代间隔**: 1秒
- **100秒总量**: 64 MB × 100 = **~6.4 GB**

### 总数据量 (双进程)
- **All2All**: ~90 GB
- **KV Cache**: ~6.4 GB
- **合计**: **~96.4 GB** (100秒)

---

## 8. 关键代码位置

### 配置相关
- **运行时长**: `mixed_all2all_kv_with_monitor.py:586`
  ```python
  run_duration = int(os.getenv("RUN_DURATION", "60"))
  ```

- **All2All数据量**: `mixed_all2all_kv_with_monitor.py:189-195`
  ```python
  traffic_matrix = torch.randint(
      low=30 * 1024 * 1024,
      high=60 * 1024 * 1024,
      size=(self.world_size, self.world_size)
  )
  ```

- **KV数据规格**: `mixed_all2all_kv_with_monitor.py:357`
  ```python
  kv_shape = (2, 32, 512, 512)
  dtype = torch.float16
  ```

### 日志输出
- **All2All日志**: `[EVAL] PUT/GET` 标记
- **吞吐量计算**: `client.cpp:721-724` (已修复)
- **性能分析**: `analyze_logs.py` 自动生成图表

---

## 9. 建议汇报内容

### 实验设置摘要
```
运行时长: 100秒
测试场景: 4种 (doubleNIC_baseline/balance, singleNIC_baseline/balance)
All2All数据量: 30-60 MB/次, 持续运行
KV Cache数据量: 32 MB/次 (PUT), 1秒/次
总数据传输: ~96 GB (100秒, 双进程)
性能指标: 延迟(Mean/Median/P95/P99), 吞吐量, 标准差
warm-up: 前10次操作不计入统计
```

### 关键结果
- Baseline vs Balance性能对比
- 双网卡 vs 单网卡场景对比
- 负载均衡效果分析
- 尾延迟改善情况
