#!/bin/bash
# 场景1 Node 1 脚本 - 均匀负载

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario1_uniform_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 1: Uniform Load Test (Node 1)"
echo "=========================================="
echo ""

# 配置
export RUN_DURATION=60
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"

MASTER_ADDR="10.0.14.1"
MASTER_PORT="29500"
NPROC_PER_NODE=2
NNODES=2

# 检查 MOONCAKE_USE_STATIC_DEVICE_SELECTION 是否设置
if [ -z "$MOONCAKE_USE_STATIC_DEVICE_SELECTION" ]; then
    echo "❌ Error: MOONCAKE_USE_STATIC_DEVICE_SELECTION not set"
    echo "Please run with:"
    echo "  MOONCAKE_USE_STATIC_DEVICE_SELECTION=1 bash $0  # for Baseline"
    echo "  MOONCAKE_USE_STATIC_DEVICE_SELECTION=0 bash $0  # for Monitor"
    exit 1
fi

if [ "$MOONCAKE_USE_STATIC_DEVICE_SELECTION" = "1" ]; then
    TEST_NAME="Baseline"
    LOG_SUFFIX="baseline"
else
    TEST_NAME="Monitor"
    LOG_SUFFIX="monitor"
fi

echo ">>> Running ${TEST_NAME} on Node 1..."
echo "Waiting for Node 0 to start..."
echo ""

export LOCAL_HOSTNAME="10.0.14.2"
torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=1 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_${LOG_SUFFIX}_node1.log"

echo ""
echo "Node 1 test completed!"
echo "Log: ${LOG_PREFIX}_${LOG_SUFFIX}_node1.log"
