#!/bin/bash
# 场景2: 不均匀负载 - 在特定NIC制造拥塞
# 预期: Monitor方案显著优于Baseline

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_PREFIX="${RESULTS_DIR}/scenario2_imbalanced_${TIMESTAMP}"

echo "=========================================="
echo "Scenario 2: Imbalanced Load Test"
echo "=========================================="
echo "Creating congestion on rocep26s0f0 (first NIC)"
echo ""

# 配置
export RUN_DURATION=60
export MASTER_SERVER="10.0.14.1:50052"
export LOCAL_HOSTNAME="10.0.14.1"
export MC_METADATA_SERVER="http://127.0.0.1:8080/metadata"
export PROTOCOL="rdma"
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"

# 拥塞设备 (Baseline会一直用这个)
CONGESTED_DEVICE="rocep26s0f0"
TARGET_SERVER="10.0.14.2"  # 根据你的集群配置修改

# === 测试 1: Baseline (静态选择 - 会被拥塞影响) ===
echo ">>> Running Baseline (Static Selection) with Background Traffic..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1

# 启动后台流量制造拥塞
echo "Starting background traffic on ${CONGESTED_DEVICE}..."
"${SCRIPT_DIR}/create_background_traffic.sh" "${CONGESTED_DEVICE}" "${TARGET_SERVER}" 40Gbps &
BG_PID=$!
echo "Background traffic started (PID: ${BG_PID})"
sleep 5  # 等待流量稳定

# 运行测试
torchrun --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=127.0.0.1 \
    --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_baseline.log"

# 停止后台流量
echo "Stopping background traffic..."
kill ${BG_PID} 2>/dev/null || true
wait ${BG_PID} 2>/dev/null || true
sleep 10

# === 测试 2: Monitor (动态选择 - 应该避开拥塞) ===
echo ">>> Running Monitor (Dynamic Selection) with Background Traffic..."
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0

# 重新启动后台流量
echo "Starting background traffic on ${CONGESTED_DEVICE}..."
"${SCRIPT_DIR}/create_background_traffic.sh" "${CONGESTED_DEVICE}" "${TARGET_SERVER}" 40Gbps &
BG_PID=$!
echo "Background traffic started (PID: ${BG_PID})"
sleep 5

# 运行测试
torchrun --nproc_per_node=2 \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=127.0.0.1 \
    --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | tee "${LOG_PREFIX}_monitor.log"

# 停止后台流量
echo "Stopping background traffic..."
kill ${BG_PID} 2>/dev/null || true
wait ${BG_PID} 2>/dev/null || true

echo ""
echo "=========================================="
echo "Scenario 2 Completed!"
echo "=========================================="
echo "Logs saved to:"
echo "  Baseline: ${LOG_PREFIX}_baseline.log"
echo "  Monitor:  ${LOG_PREFIX}_monitor.log"
echo ""
echo "Expected: Monitor significantly faster than Baseline"
