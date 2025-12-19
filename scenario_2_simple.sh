#!/bin/bash
# 简化版场景2: 强制 All2All 只使用第一个 NIC (模拟拥塞)
# KV Cache 可以动态选择

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario2_simple_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 2 (Simplified): Force All2All to NIC0"
echo "=========================================="
echo ""

# 基础配置
export RUN_DURATION=60
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"

MASTER_ADDR="10.0.14.1"
MASTER_PORT="29500"
NPROC_PER_NODE=2
NNODES=2

# === 测试 1: Baseline - All2All和KV都用第一个NIC ===
echo ">>> Test 1: Baseline (All traffic to first NIC)..."
export DEVICE_NAME="rocep26s0f0"  # 只使用第一个设备
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1

echo "⚠️  请在 Node 1 上同时运行:"
echo "   DEVICE_NAME=rocep26s0f0 MOONCAKE_USE_STATIC_DEVICE_SELECTION=1 bash scenario_2_simple_node1.sh"
echo ""
read -p "按 Enter 开始 Node 0..." 

export LOCAL_HOSTNAME="10.0.14.1"
torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_baseline.log"

sleep 10

# === 测试 2: Monitor - All2All用第一个NIC,KV动态选择 ===
echo ">>> Test 2: Monitor (KV can use both NICs)..."
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"  # 提供两个设备
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0  # KV使用动态选择

# 注意: All2All 仍然受 NCCL_IB_HCA 限制
export NCCL_IB_HCA="rocep26s0f0"  # 强制 NCCL 只用第一个

echo "⚠️  请在 Node 1 上同时运行:"
echo "   DEVICE_NAME=rocep26s0f0,rocep62s0f0 MOONCAKE_USE_STATIC_DEVICE_SELECTION=0 NCCL_IB_HCA=rocep26s0f0 bash scenario_2_simple_node1.sh"
echo ""
read -p "按 Enter 开始 Node 0..." 

export LOCAL_HOSTNAME="10.0.14.1"
torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_monitor.log"

unset NCCL_IB_HCA

echo ""
echo "=========================================="
echo "Test Completed!"
echo "=========================================="
echo "Logs:"
echo "  Baseline: ${LOG_PREFIX}_baseline.log"
echo "  Monitor:  ${LOG_PREFIX}_monitor.log"
echo ""
echo "Analyze with:"
echo "  python3 analyze_results.py ${LOG_PREFIX}_baseline.log ${LOG_PREFIX}_monitor.log"
