#!/bin/bash
# 双节点评估 - 主控脚本 (在 Node 0 运行)
# 通过 SSH 自动在 Node 1 启动对应脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

NODE1_HOST="10.0.14.2"
NODE1_USER="jiahuawang"  # 修改为实际用户名
NODE1_SCRIPT_DIR="/home/jiahuawang/test/myfile/all_to_all"

echo "=========================================="
echo "双节点评估 - 自动启动"
echo "=========================================="
echo "Node 0: 本机 (10.0.14.1)"
echo "Node 1: ${NODE1_HOST}"
echo ""

# 检查 SSH 连接
echo "检查到 Node 1 的 SSH 连接..."
if ! ssh -o ConnectTimeout=5 ${NODE1_USER}@${NODE1_HOST} "echo 'SSH OK'" &>/dev/null; then
    echo "❌ Error: 无法 SSH 到 Node 1 (${NODE1_HOST})"
    echo "请确保:"
    echo "  1. Node 1 可以通过 SSH 访问"
    echo "  2. 已配置免密登录 (ssh-copy-id)"
    echo "  3. 修改此脚本中的 NODE1_USER"
    exit 1
fi
echo "✅ SSH 连接正常"
echo ""

# 选择场景
echo "请选择测试场景:"
echo "  1) 场景1: 均匀负载"
echo "  2) 场景2: 不均匀负载 (简化版,推荐)"
echo "  3) 场景2: 不均匀负载 (完整版)"
echo "  4) 场景3: 动态负载"
echo ""
read -p "选择 (1-4): " SCENARIO

case $SCENARIO in
    1)
        NODE0_SCRIPT="scenario_1_uniform_load.sh"
        NODE1_SCRIPT="scenario_1_uniform_load_node1.sh"
        SCENARIO_NAME="Scenario 1"
        ;;
    2)
        NODE0_SCRIPT="scenario_2_simple.sh"
        NODE1_SCRIPT="scenario_2_simple_node1.sh"
        SCENARIO_NAME="Scenario 2 (Simple)"
        ;;
    3)
        NODE0_SCRIPT="scenario_2_imbalanced_load.sh"
        NODE1_SCRIPT="scenario_2_imbalanced_load_node1.sh"
        SCENARIO_NAME="Scenario 2 (Full)"
        ;;
    4)
        NODE0_SCRIPT="scenario_3_dynamic_load.sh"
        NODE1_SCRIPT="scenario_3_dynamic_load_node1.sh"
        SCENARIO_NAME="Scenario 3"
        ;;
    *)
        echo "无效选择"
        exit 1
        ;;
esac

echo ""
echo "=========================================="
echo "运行: ${SCENARIO_NAME}"
echo "=========================================="
echo ""
echo "Node 0 脚本: ${NODE0_SCRIPT}"
echo "Node 1 脚本: ${NODE1_SCRIPT}"
echo ""
echo "⚠️  准备工作:"
echo "  1. 确保两个节点都已编译 Mooncake"
echo "  2. 确保 Mooncake Master 在 Node 0 运行"
echo "  3. 确保 Monitor Daemon 在两个节点都运行"
echo ""
read -p "按 Enter 继续,或 Ctrl+C 取消..."

# 启动 Node 1 (通过 SSH)
echo ""
echo ">>> 在 Node 1 启动对应脚本..."
ssh ${NODE1_USER}@${NODE1_HOST} "cd ${NODE1_SCRIPT_DIR} && bash ${NODE1_SCRIPT}" &
NODE1_PID=$!

echo "Node 1 已启动 (SSH PID: ${NODE1_PID})"
sleep 3

# 启动 Node 0 (本机)
echo ""
echo ">>> 在 Node 0 启动脚本..."
bash "${SCRIPT_DIR}/${NODE0_SCRIPT}"

# 等待 Node 1 完成
echo ""
echo "等待 Node 1 完成..."
wait ${NODE1_PID}

echo ""
echo "=========================================="
echo "双节点测试完成!"
echo "=========================================="
echo ""
echo "查看结果:"
echo "  Node 0 日志: evaluation_results/"
echo "  Node 1 日志: 通过 SSH 访问 ${NODE1_HOST}:${NODE1_SCRIPT_DIR}/evaluation_results/"
