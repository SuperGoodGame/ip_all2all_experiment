# 双节点评估 - 快速指南

## 🎯 双节点配置

- **Node 0**: 10.0.14.1 (主节点)
- **Node 1**: 10.0.14.2 (从节点)

## 🚀 方式1: 自动启动 (推荐)

在 Node 0 运行:

```bash
cd /home/jiahuawang/test/myfile/all_to_all

# 修改脚本中的 NODE1_USER
vim run_dual_node_evaluation.sh  # 修改 NODE1_USER="your_username"

# 运行自动脚本
bash run_dual_node_evaluation.sh
```

脚本会自动通过 SSH 启动 Node 1 的对应测试。

---

## 🚀 方式2: 手动启动

### 场景1: 均匀负载

#### Baseline 测试

**Node 1** (先启动):
```bash
cd /home/jiahuawang/test/myfile/all_to_all
MOONCAKE_USE_STATIC_DEVICE_SELECTION=1 bash scenario_1_uniform_load_node1.sh
```

**Node 0** (5秒内启动):
```bash
cd /home/jiahuawang/test/myfile/all_to_all
bash scenario_1_uniform_load.sh
# 选择 Baseline, 按 Enter
```

#### Monitor 测试

**Node 1**:
```bash
MOONCAKE_USE_STATIC_DEVICE_SELECTION=0 bash scenario_1_uniform_load_node1.sh
```

**Node 0**:
```bash
bash scenario_1_uniform_load.sh
# 选择 Monitor, 按 Enter
```

---

### 场景2: 不均匀负载 (推荐)

#### Baseline 测试

**Node 1**:
```bash
cd /home/jiahuawang/test/myfile/all_to_all
DEVICE_NAME="rocep26s0f0" \
MOONCAKE_USE_STATIC_DEVICE_SELECTION=1 \
bash scenario_2_simple_node1.sh
```

**Node 0**:
```bash
bash scenario_2_simple.sh
# 按提示操作
```

#### Monitor 测试

**Node 1**:
```bash
DEVICE_NAME="rocep26s0f0,rocep62s0f0" \
MOONCAKE_USE_STATIC_DEVICE_SELECTION=0 \
NCCL_IB_HCA="rocep26s0f0" \
bash scenario_2_simple_node1.sh
```

**Node 0**:
```bash
bash scenario_2_simple.sh
# 按提示操作
```

---

## 📊 结果收集

### Node 0 (主节点)

```bash
cd evaluation_results/
ls -lh *.log
```

### Node 1 (从节点)

```bash
ssh 10.0.14.2
cd /home/jiahuawang/test/myfile/all_to_all/evaluation_results/
ls -lh *.log
```

### 合并分析

从 Node 1 复制日志到 Node 0:

```bash
# 在 Node 0 执行
cd /home/jiahuawang/test/myfile/all_to_all/evaluation_results/
scp 10.0.14.2:/home/jiahuawang/test/myfile/all_to_all/evaluation_results/*_node1.log .
```

然后分析 Node 0 的日志:

```bash
python3 analyze_results.py \
    scenario2_simple_*_baseline.log \
    scenario2_simple_*_monitor.log
```

---

## ⚙️ 前置条件检查

### Node 0

```bash
# 1. Monitor daemon 运行
ps aux | grep monitor_daemon

# 2. Mooncake master 运行
ps aux | grep mooncake_master

# 3. 网卡可用
ibv_devices
```

### Node 1

```bash
# SSH 到 Node 1
ssh 10.0.14.2

# 1. Monitor daemon 运行
ps aux | grep monitor_daemon

# 2. 网卡可用
ibv_devices

# 3. 到 Node 0 的连接
ping -c 3 10.0.14.1
```

---

## 🐛 故障排查

### 问题1: NCCL 超时

**症状**:
```
NCCL bootstrap connection timeout
```

**解决**:
- 确保两个节点在 10 秒内启动
- 检查防火墙设置
- 确认 RDMA 网络连通

### 问题2: Node 1 日志不同步

**原因**: Node 1 脚本可能启动失败

**解决**:
```bash
# 在 Node 1 检查
ssh 10.0.14.2 "tail -f /home/jiahuawang/test/myfile/all_to_all/evaluation_results/*.log"
```

### 问题3: SSH 连接问题

**配置免密登录**:
```bash
# 在 Node 0 执行
ssh-keygen -t rsa  # 如果还没有 SSH key
ssh-copy-id jiahuawang@10.0.14.2
ssh 10.0.14.2 "echo 'SSH OK'"  # 测试
```

---

## 💡 快速测试

验证双节点通信:

**Node 1**:
```bash
export RUN_DURATION=10
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"
export LOCAL_HOSTNAME="10.0.14.2"
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"

torchrun --nproc_per_node=2 --nnodes=2 --node_rank=1 \
    --master_addr=10.0.14.1 --master_port=29500 \
    mixed_all2all_kv_with_monitor.py
```

**Node 0**:
```bash
export RUN_DURATION=10
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"
export LOCAL_HOSTNAME="10.0.14.1"
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"

torchrun --nproc_per_node=2 --nnodes=2 --node_rank=0 \
    --master_addr=10.0.14.1 --master_port=29500 \
    mixed_all2all_kv_with_monitor.py
```

如果能运行 10 秒无错误,双节点配置正常! ✅

---

## 📈 预期结果

在场景2 (不均匀负载) 中:

| 指标 | Baseline (单NIC) | Monitor (双NIC) | 改善 |
|------|------------------|----------------|------|
| KV 延迟 | 高 (受All2All影响) | 低 (避开拥塞) | **40%+** |
| All2All 延迟 | 相同 (都在NIC0) | 相同 | - |
| 负载分布 | NIC0=100%, NIC1=0% | NIC0≈60%, NIC1≈40% | 均衡 |

**关键点**: Monitor 会让 KV 流量智能地避开被 All2All 占用的第一个 NIC!
