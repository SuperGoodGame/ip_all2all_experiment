#!/bin/bash
# 主测试脚本 - 自动运行所有场景并生成报告

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

echo "=========================================="
echo "RDMA Traffic-Aware Device Selection"
echo "Comprehensive Evaluation Suite"
echo "=========================================="
echo ""

# 设置权限
chmod +x scenario_*.sh create_background_traffic.sh analyze_results.py

# 检查依赖
echo "Checking dependencies..."
command -v python3 >/dev/null 2>&1 || { echo "Error: python3 not found"; exit 1; }
command -v torchrun >/dev/null 2>&1 || { echo "Error: torchrun not found"; exit 1; }

python3 -c "import numpy, matplotlib" 2>/dev/null || {
    echo "Installing Python dependencies..."
    pip install numpy matplotlib
}

# 创建结果目录
RESULTS_DIR="${SCRIPT_DIR}/evaluation_results"
mkdir -p "${RESULTS_DIR}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
SUMMARY_FILE="${RESULTS_DIR}/evaluation_summary_${TIMESTAMP}.txt"

echo "Results will be saved to: ${RESULTS_DIR}"
echo ""

# 执行测试场景
run_scenario() {
    local scenario_num=$1
    local scenario_name=$2
    local script_name=$3
    
    echo ""
    echo "=========================================="
    echo "Running Scenario ${scenario_num}: ${scenario_name}"
    echo "=========================================="
    echo ""
    
    if [ -f "${script_name}" ]; then
        bash "${script_name}" 2>&1 | tee "${RESULTS_DIR}/scenario${scenario_num}_run.log"
        
        # 查找生成的日志文件
        local baseline_log=$(ls -t "${RESULTS_DIR}"/scenario${scenario_num}_*_baseline.log 2>/dev/null | head -1)
        local monitor_log=$(ls -t "${RESULTS_DIR}"/scenario${scenario_num}_*_monitor.log 2>/dev/null | head -1)
        
        if [ -f "${baseline_log}" ] && [ -f "${monitor_log}" ]; then
            echo ""
            echo "Analyzing Scenario ${scenario_num} results..."
            python3 analyze_results.py "${baseline_log}" "${monitor_log}" \
                --output "${RESULTS_DIR}/scenario${scenario_num}_comparison.png" \
                | tee -a "${SUMMARY_FILE}"
        else
            echo "Warning: Log files not found for Scenario ${scenario_num}"
        fi
    else
        echo "Error: Script ${script_name} not found"
    fi
}

# === 场景 1: 均匀负载 ===
run_scenario 1 "Uniform Load" "scenario_1_uniform_load.sh"

# === 场景 2: 不均匀负载 ===
run_scenario 2 "Imbalanced Load" "scenario_2_imbalanced_load.sh"

# === 场景 3: 动态负载 ===
run_scenario 3 "Dynamic Load" "scenario_3_dynamic_load.sh"

# 生成最终报告
echo ""
echo "=========================================="
echo "EVALUATION COMPLETE"
echo "=========================================="
echo ""
echo "Summary saved to: ${SUMMARY_FILE}"
echo "Comparison plots:"
for plot in "${RESULTS_DIR}"/scenario*_comparison.png; do
    [ -f "$plot" ] && echo "  - $plot"
done
echo ""
echo "All logs are in: ${RESULTS_DIR}"
echo ""

# 快速摘要
echo "Quick Summary:" | tee -a "${SUMMARY_FILE}"
echo "=============" | tee -a "${SUMMARY_FILE}"
for i in 1 2 3; do
    echo "" | tee -a "${SUMMARY_FILE}"
    echo "Scenario ${i}:" | tee -a "${SUMMARY_FILE}"
    grep "Improvement:" "${RESULTS_DIR}/scenario${i}_comparison.png" 2>/dev/null || echo "  (Results not available)" | tee -a "${SUMMARY_FILE}"
done

echo ""
echo "Done! 🎉"
