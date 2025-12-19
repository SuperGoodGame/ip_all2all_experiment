#!/bin/bash
# 主机 B (节点 1) 启动脚本
# 用法: bash run_node1.sh

# ========================================
# 配置区域 - 根据实际情况修改
# ========================================

# 主节点 IP（主机 A 的 IP）- 必须与节点 0 相同
MASTER_ADDR=${MASTER_ADDR:-"10.0.14.1"}

# PyTorch 分布式端口 - 必须与节点 0 相同
MASTER_PORT=${MASTER_PORT:-"29500"}

# 每个节点的 GPU 数量
NPROC_PER_NODE=${NPROC_PER_NODE:-2}

# 总节点数
NNODES=${NNODES:-2}

# 本节点编号（主机 B 是 1）
NODE_RANK=1

# 计算总 GPU 数
WORLD_SIZE=$((NPROC_PER_NODE * NNODES))

# 本机 IP（主机 B 的 IP）
LOCAL_IP=${LOCAL_IP:-"10.0.14.2"}

# Mooncake 配置（指向主机 A 的 master）
export MASTER_SERVER="${MASTER_SERVER:-${MASTER_ADDR}:50051}"
export MC_METADATA_SERVER="${MC_METADATA_SERVER:-http://${MASTER_ADDR}:8080/metadata}"
# export PROTOCOL="${PROTOCOL:-tcp}"
export DEVICE_NAME="${DEVICE_NAME:-}"
export LOCAL_HOSTNAME="${LOCAL_HOSTNAME:-${LOCAL_IP}}"
export RUN_DURATION="${RUN_DURATION:-60}"

# NCCL 配置
export NCCL_DEBUG=INFO
export NCCL_DEBUG_SUBSYS=INIT,NET
export NCCL_SOCKET_IFNAME=rdma0  # 使用 RDMA 网络接口
export NCCL_IB_HCA=rocep26s0f0,rocep62s0f0  # 指定 IB 设备

# ========================================
# 显示配置信息
# ========================================
echo "=========================================="
echo "主机 B (节点 1) 启动配置"
echo "=========================================="
echo "分布式配置:"
echo "  MASTER_ADDR: $MASTER_ADDR (指向主机 A)"
echo "  MASTER_PORT: $MASTER_PORT"
echo "  NODE_RANK: $NODE_RANK"
echo "  NNODES: $NNODES"
echo "  NPROC_PER_NODE: $NPROC_PER_NODE"
echo "  WORLD_SIZE: $WORLD_SIZE"
echo ""
echo "Mooncake 配置:"
echo "  MASTER_SERVER: $MASTER_SERVER (指向主机 A)"
echo "  MC_METADATA_SERVER: $MC_METADATA_SERVER (指向主机 A)"
echo "  PROTOCOL: $PROTOCOL"
echo "  LOCAL_HOSTNAME: $LOCAL_HOSTNAME (本机 IP)"
echo "  RUN_DURATION: $RUN_DURATION"
echo "=========================================="
echo ""

# 检查到主节点的连接
echo "检查到主节点 ($MASTER_ADDR) 的网络连接..."
if ! ping -c 1 -W 2 $MASTER_ADDR &> /dev/null; then
    echo "❌ 错误: 无法 ping 通主节点 $MASTER_ADDR"
    echo "   请检查网络连接"
    exit 1
else
    echo "✅ 网络连接正常"
fi

# 检查 Mooncake master server 是否可达
echo "检查 Mooncake master server..."
if ! nc -zv $(echo $MASTER_SERVER | cut -d: -f1) $(echo $MASTER_SERVER | cut -d: -f2) 2>&1 | grep -q succeeded; then
    echo "❌ 错误: 无法连接到 Mooncake master server ($MASTER_SERVER)"
    echo "   请确保主机 A 上的 Mooncake master server 正在运行"
    exit 1
else
    echo "✅ Mooncake master server 可达"
fi

echo ""
echo "⚠️  重要提示:"
echo "   请确保主机 A (节点 0) 已经启动或即将启动"
echo "   两个节点需要在 10 秒内启动以避免超时"
echo ""
read -p "按 Enter 继续，或 Ctrl+C 取消..."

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
echo "节点 1 已停止"
echo "=========================================="
