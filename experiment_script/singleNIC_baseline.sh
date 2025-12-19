#!/bin/bash
# 主机 A (节点 0) 启动脚本
# 用法: bash run_node0.sh

# 工作目录
cd ..
# ========================================
# 配置区域 - 根据实际情况修改
# ========================================

# 主节点 IP（主机 A 的 IP）
MASTER_ADDR=${MASTER_ADDR:-"10.0.14.1"}

# PyTorch 分布式端口
MASTER_PORT=${MASTER_PORT:-"29500"}

# 每个节点的 GPU 数量
NPROC_PER_NODE=${NPROC_PER_NODE:-2}

# 总节点数
NNODES=${NNODES:-2}

# 本节点编号（主机 A 是 0）
NODE_RANK=0

# 计算总 GPU 数
WORLD_SIZE=$((NPROC_PER_NODE * NNODES))

# Mooncake 配置
export MASTER_SERVER="${MASTER_SERVER:-${MASTER_ADDR}:50052}"
export MC_METADATA_SERVER="${MC_METADATA_SERVER:-http://${MASTER_ADDR}:8080/metadata}"
export PROTOCOL="${PROTOCOL:-rdma}"
export DEVICE_NAME="${DEVICE_NAME:-}"
export LOCAL_HOSTNAME="${LOCAL_HOSTNAME:-${MASTER_ADDR}}"
export RUN_DURATION="${RUN_DURATION:-100}"

# 启用/禁用 baseline 模式（静态设备选择）
export MOONCAKE_USE_STATIC_DEVICE_SELECTION="${MOONCAKE_USE_STATIC_DEVICE_SELECTION:-1}"

# NCCL 配置（可选，用于调试）
# export NCCL_DEBUG=INFO
# export NCCL_DEBUG_SUBSYS=ALL
# export NCCL_SOCKET_IFNAME=eth0

# 网卡配置 ：
# 只使用第一个 RDMA 网卡（对应 rocep26s0f0）
export NCCL_IB_HCA=rocep26s0f0
export NCCL_SOCKET_IFNAME=rdma0

# 或者只使用第二个 RDMA 网卡（对应 rocep62s0f0）
# export NCCL_IB_HCA=rocep62s0f0
# export NCCL_SOCKET_IFNAME=rdma2

# 自动模式
# export NCCL_IB_HCA=
# export NCCL_SOCKET_IFNAME=

# ========================================
# 显示配置信息
# ========================================
echo "=========================================="
echo "主机 A (节点 0) 启动配置"
echo "=========================================="
echo "分布式配置:"
echo "  MASTER_ADDR: $MASTER_ADDR"
echo "  MASTER_PORT: $MASTER_PORT"
echo "  NODE_RANK: $NODE_RANK"
echo "  NNODES: $NNODES"
echo "  NPROC_PER_NODE: $NPROC_PER_NODE"
echo "  WORLD_SIZE: $WORLD_SIZE"
echo ""
echo "Mooncake 配置:"
echo "  MASTER_SERVER: $MASTER_SERVER"
echo "  MC_METADATA_SERVER: $MC_METADATA_SERVER"
echo "  PROTOCOL: $PROTOCOL"
echo "  LOCAL_HOSTNAME: $LOCAL_HOSTNAME"
echo "  RUN_DURATION: $RUN_DURATION"
echo "=========================================="
echo ""

# 检查 Mooncake master server 是否运行
echo "检查 Mooncake master server..."
if ! nc -zv $(echo $MASTER_SERVER | cut -d: -f1) $(echo $MASTER_SERVER | cut -d: -f2) 2>&1 | grep -q succeeded; then
    echo "⚠️  警告: 无法连接到 Mooncake master server ($MASTER_SERVER)"
    echo "   请确保在启动此脚本前先运行 Mooncake master server"
    echo ""
    read -p "是否继续? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo "✅ Mooncake master server 运行正常"
fi

echo ""
echo "准备启动... (3秒后开始)"
sleep 3

# ========================================
# 启动程序
# ========================================
torchrun \
    --nproc_per_node=$NPROC_PER_NODE \
    --nnodes=$NNODES \
    --node_rank=$NODE_RANK \
    --master_addr=$MASTER_ADDR \
    --master_port=$MASTER_PORT \
    mixed_all2all_kv_with_monitor.py

echo ""
echo "=========================================="
echo "节点 0 已停止"
echo "=========================================="
