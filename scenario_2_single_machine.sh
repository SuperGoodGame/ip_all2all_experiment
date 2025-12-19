#!/bin/bash
# 场景2 简化版 - 单机双进程模拟 (用于本地测试)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario2_single_machine_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 2 (Single Machine): Imbalanced Load"
echo "=========================================="
echo "模拟双节点: 使用单机多进程"
echo ""

# 配置
export RUN_DURATION=60
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"
export LOCAL_HOSTNAME="10.0.14.1"

MASTER_ADDR="127.0.0.1"
MASTER_PORT="29500"
NPROC_PER_NODE=2  # 每个"节点"2个GPU
NNODES=1          # 单机模式

# === 测试 1: Baseline ===
echo ">>> Test 1: Baseline (Static, first NIC only)..."
export DEVICE_NAME="rocep26s0f0"
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1

torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_baseline.log"

echo "Baseline completed. Waiting 10s..."
sleep 10

# === 测试 2: Monitor ===
echo ">>> Test 2: Monitor (Dynamic, can use both NICs)..."
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0
export NCCL_IB_HCA="rocep26s0f0"  # All2All仍然只用第一个

torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_monitor.log"

unset NCCL_IB_HCA

echo ""
echo "=========================================="
echo "Single Machine Test Completed!"
echo "=========================================="
echo "Logs:"
echo "  Baseline: ${LOG_PREFIX}_baseline.log"
echo "  Monitor:  ${LOG_PREFIX}_monitor.log"
echo ""
echo "分析结果:"
echo "  python3 analyze_results.py \\"
echo "    ${LOG_PREFIX}_baseline.log \\"
echo "    ${LOG_PREFIX}_monitor.log"
echo ""
echo "注意: 单机测试可能无法完全展现双节点的性能差异"
echo "      建议在有真实双节点环境时使用 scenario_2_simple.sh"
