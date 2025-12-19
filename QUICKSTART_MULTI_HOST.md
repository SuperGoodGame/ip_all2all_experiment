# 多主机部署快速开始

## 🎯 目标

在两台主机上运行 all2all 和 KV cache 混合测试，实现：
- **All2All**: 跨主机的 GPU 间通信
- **KV Cache**: 跨主机的分布式 KV 存储

## 📋 前提条件

- ✅ 两台主机，每台至少 2 个 GPU
- ✅ 两台主机网络互通
- ✅ 相同的代码和环境

## 🚀 快速部署（3 步）

### 步骤 1: 运行配置检查

在**两台主机**上分别运行：

```bash
cd /home/jiahuawang/test/myfile/all_to_all
bash check_deployment.sh
```

按提示输入信息，检查配置是否正确。

### 步骤 2: 启动 Mooncake Master（仅主机 A）

**主机 A** 上：

```bash
# Terminal 1
cd /home/jiahuawang/test/Mooncake
./build/mooncake-transfer-engine/bin/mooncake_master_server \
    --metadata_server http://10.0.14.1:8080/metadata
```

将 `10.0.14.1` 替换为你的主机 A 实际 IP。

### 步骤 3: 启动测试程序

**主机 A** 上：
```bash
# Terminal 2
cd /home/jiahuawang/test/myfile/all_to_all

# 方式 1: 使用脚本（推荐）
bash run_node0.sh

# 方式 2: 手动指定（如需自定义）
export MASTER_ADDR="10.0.14.1"
export LOCAL_HOSTNAME="10.0.14.1"
bash run_node0.sh
```

**主机 B** 上（在主机 A 启动后 10 秒内）：
```bash
cd /home/jiahuawang/test/myfile/all_to_all

# 方式 1: 使用脚本（推荐）
export MASTER_ADDR="10.0.14.1"      # 主机 A 的 IP
export LOCAL_HOSTNAME="10.0.14.2"   # 主机 B 的 IP
bash run_node1.sh

# 方式 2: 手动指定
export MASTER_ADDR="10.0.14.1"
export LOCAL_HOSTNAME="10.0.14.2"
bash run_node1.sh
```

## 📊 预期输出

**主机 A**:
```
[Main-0] Distributed setup complete: rank=0/4, device=cuda:0
[Main-1] Distributed setup complete: rank=1/4, device=cuda:1
[All2All-0] Worker started
[KV-0] MooncakeConnector setup completed
[All2All-0] Iteration 10: 75.50MB transferred in 15.20ms
[KV-0] Put iteration 10: size=16.00MB, time=8.50ms
```

**主机 B**:
```
[Main-2] Distributed setup complete: rank=2/4, device=cuda:0
[Main-3] Distributed setup complete: rank=3/4, device=cuda:1
[All2All-2] Worker started
[KV-2] MooncakeConnector setup completed
[All2All-2] Iteration 10: 80.20MB transferred in 16.80ms
[KV-2] Get iteration 10: time=6.20ms
```

## ⚙️ 关键配置参数

| 参数 | 主机 A | 主机 B | 说明 |
|------|--------|--------|------|
| `MASTER_ADDR` | `10.0.14.1` | `10.0.14.1` | **必须相同**，指向主机 A |
| `NODE_RANK` | `0` | `1` | **必须不同** |
| `LOCAL_HOSTNAME` | `10.0.14.1` | `10.0.14.2` | 各自的 IP |
| `MASTER_SERVER` | `10.0.14.1:50051` | `10.0.14.1:50051` | **必须相同** |

## 🔧 自定义配置

### 修改 GPU 数量

每台主机 4 个 GPU：
```bash
export NPROC_PER_NODE=4
bash run_node0.sh  # 或 run_node1.sh
```

### 修改端口

```bash
export MASTER_PORT=29501
bash run_node0.sh
```

### 使用 RDMA（如果硬件支持）

```bash
export PROTOCOL="rdma"
export DEVICE_NAME="rocep26s0f0"
bash run_node0.sh
```

### 调整运行时间

```bash
export RUN_DURATION=120  # 运行 120 秒
bash run_node0.sh
```

## 🐛 常见问题

### 问题 1: 连接超时

**症状**: `NCCL initialization timeout`

**解决**:
```bash
# 增加超时时间
export NCCL_TIMEOUT=3600
bash run_node0.sh
```

### 问题 2: Mooncake 连接失败

**症状**: `Failed to setup Mooncake store`

**解决**:
1. 检查 master server 是否运行：`ps aux | grep mooncake_master`
2. 检查端口是否开放：`nc -zv 10.0.14.1 50051`
3. 检查防火墙：`sudo ufw allow 50051/tcp`

### 问题 3: 无法 ping 通另一台主机

**解决**:
1. 检查网络连接
2. 检查防火墙规则
3. 确认 IP 地址正确

### 问题 4: Rank 数量不匹配

**症状**: `Expected world_size=4, got 2`

**解决**:
- 确保 `NNODES=2` 在两台主机上相同
- 确保几乎同时启动两个节点

## 📁 文件清单

- ✅ `mixed_all2all_kv_connector.py` - 主程序（不需要修改）
- ✅ `run_node0.sh` - 主机 A 启动脚本
- ✅ `run_node1.sh` - 主机 B 启动脚本
- ✅ `check_deployment.sh` - 配置检查脚本
- ✅ `MULTI_HOST_DEPLOYMENT.md` - 详细部署文档
- ✅ `QUICKSTART_MULTI_HOST.md` - 本快速指南

## 🔄 同步代码到主机 B

在主机 A 上运行：

```bash
# 使用 rsync 同步
rsync -avz /home/jiahuawang/test/myfile/all_to_all/ \
    username@10.0.14.2:/home/jiahuawang/test/myfile/all_to_all/

# 或使用 scp
scp -r /home/jiahuawang/test/myfile/all_to_all/ \
    username@10.0.14.2:/home/jiahuawang/test/myfile/all_to_all/
```

## ✅ 验证部署成功

如果看到以下输出，说明部署成功：

1. ✅ 两台主机都显示正确的 rank 和 world_size
2. ✅ All2All 操作正常执行并显示统计
3. ✅ KV 操作正常执行 Put/Get
4. ✅ 没有连接错误或超时

## 📖 更多信息

- 详细配置: `MULTI_HOST_DEPLOYMENT.md`
- 参数参考: `KEY_PARAMETERS_REFERENCE.md`
- 配置修复: `CONFIG_FIX_SUMMARY.md`

## 💡 提示

1. **代码不需要修改** - 使用相同的代码文件
2. **通过环境变量区分** - 不同的 `NODE_RANK` 和 `LOCAL_HOSTNAME`
3. **同时启动** - 两个节点在 10 秒内启动
4. **Master 在 A** - Mooncake master server 只在主机 A 运行

## 🎬 完整启动流程

```bash
# 1. 主机 A - Terminal 1
cd /home/jiahuawang/test/Mooncake
./build/mooncake-transfer-engine/bin/mooncake_master_server \
    --metadata_server http://10.0.14.1:8080/metadata

# 2. 主机 A - Terminal 2
cd /home/jiahuawang/test/myfile/all_to_all
bash run_node0.sh

# 3. 主机 B - Terminal 1 (在步骤 2 后 10 秒内)
cd /home/jiahuawang/test/myfile/all_to_all
export MASTER_ADDR="10.0.14.1"
export LOCAL_HOSTNAME="10.0.14.2"
bash run_node1.sh
```

完成！现在你有一个跨主机的 all2all + KV cache 测试环境。
