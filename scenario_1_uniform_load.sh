#!/bin/bash
# 场景1: 均匀负载 - 验证baseline和monitor性能相近
# 所有流量自然分布,不制造额外拥塞

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario1_uniform_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 1: Uniform Load Test"
echo "=========================================="
echo "No background traffic, natural load distribution"
echo ""

# 配置
export RUN_DURATION=60  # 运行60秒
export MASTER_SERVER="10.0.14.1:50052"
export MC_METADATA_SERVER="http://10.0.14.1:8080/metadata"
export PROTOCOL="rdma"
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"  # 使用所有设备

MASTER_ADDR="10.0.14.1"
MASTER_PORT="29500"
NPROC_PER_NODE=2
NNODES=2

# === 测试 1: Baseline (静态选择第一个设备) ===
echo ">>> Running Baseline (Static Selection)..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1

echo "⚠️  请在 Node 1 (10.0.14.2) 上同时运行:"
echo "   MOONCAKE_USE_STATIC_DEVICE_SELECTION=1 bash scenario_1_uniform_load_node1.sh"
echo ""
read -p "按 Enter 开始 Node 0..." 

export LOCAL_HOSTNAME="10.0.14.1"
torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_baseline.log"

echo "Baseline test completed. Waiting 10s before next test..."
sleep 10

# === 测试 2: Monitor (动态选择) ===
echo ">>> Running Monitor (Dynamic Selection)..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0

echo "⚠️  请在 Node 1 (10.0.14.2) 上同时运行:"
echo "   MOONCAKE_USE_STATIC_DEVICE_SELECTION=0 bash scenario_1_uniform_load_node1.sh"
echo ""
read -p "按 Enter 开始 Node 0..." 

export LOCAL_HOSTNAME="10.0.14.1"
torchrun --nproc_per_node=${NPROC_PER_NODE} \
    --nnodes=${NNODES} \
    --node_rank=0 \
    --master_addr=${MASTER_ADDR} \
    --master_port=${MASTER_PORT} \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_monitor.log"

echo ""
echo "=========================================="
echo "Scenario 1 Completed!"
echo "=========================================="
echo "Logs saved to:"
echo "  Baseline: ${LOG_PREFIX}_baseline.log"
echo "  Monitor:  ${LOG_PREFIX}_monitor.log"
echo ""
echo "Expected: Similar performance (no congestion)"
