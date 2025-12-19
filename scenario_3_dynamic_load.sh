#!/bin/bash
# 场景3: 动态负载变化
# 在测试过程中动态改变后台流量,模拟真实负载波动

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario3_dynamic_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 3: Dynamic Load Test"
echo "=========================================="
echo "Load switches between NICs during test"
echo ""

# 配置
export RUN_DURATION=90  # 延长到90秒
export MASTER_SERVER="10.0.14.1:50052"
export LOCAL_HOSTNAME="10.0.14.1"
export MC_METADATA_SERVER="http://127.0.0.1:8080/metadata"
export PROTOCOL="rdma"
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"

TARGET_SERVER="10.0.14.2"

# === 测试 1: Baseline (静态选择) ===
echo ">>> Running Baseline (Static Selection) with Dynamic Load..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1

# 动态负载控制函数
dynamic_load_baseline() {
    local test_duration=$1
    local interval=$((test_duration / 3))
    
    echo "[Dynamic Load] Phase 1: Congestion on rocep26s0f0 (0-${interval}s)"
    "${SCRIPT_DIR}/create_background_traffic.sh" rocep26s0f0 "${TARGET_SERVER}" 40Gbps &
    local PID1=$!
    sleep ${interval}
    
    echo "[Dynamic Load] Phase 2: Switch to rocep62s0f0 (${interval}-$((interval*2))s)"
    kill ${PID1} 2>/dev/null || true
    "${SCRIPT_DIR}/create_background_traffic.sh" rocep62s0f0 "${TARGET_SERVER}" 40Gbps &
    local PID2=$!
    sleep ${interval}
    
    echo "[Dynamic Load] Phase 3: Both devices congested ($((interval*2))-${test_duration}s)"
    "${SCRIPT_DIR}/create_background_traffic.sh" rocep26s0f0 "${TARGET_SERVER}" 30Gbps &
    local PID3=$!
    sleep ${interval}
    
    # 清理
    kill ${PID2} ${PID3} 2>/dev/null || true
}

# 在后台运行动态负载控制
dynamic_load_baseline ${RUN_DURATION} &
LOAD_CONTROL_PID=$!

# 运行测试
torchrun --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=127.0.0.1 \
    --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_baseline.log"

wait ${LOAD_CONTROL_PID} 2>/dev/null || true
sleep 10

# === 测试 2: Monitor (动态选择 - 应该能适应变化) ===
echo ">>> Running Monitor (Dynamic Selection) with Dynamic Load..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0

dynamic_load_baseline ${RUN_DURATION} &
LOAD_CONTROL_PID=$!

torchrun --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=127.0.0.1 \
    --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_monitor.log"

wait ${LOAD_CONTROL_PID} 2>/dev/null || true

echo ""
echo "=========================================="
echo "Scenario 3 Completed!"
echo "=========================================="
echo "Logs saved to:"
echo "  Baseline: ${LOG_PREFIX}_baseline.log"
echo "  Monitor:  ${LOG_PREFIX}_monitor.log"
echo ""
echo "Expected: Monitor adapts better to changing conditions"
