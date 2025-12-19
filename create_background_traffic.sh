#!/bin/bash
# 创建后台RDMA流量以制造拥塞
# 参数: $1=设备名, $2=目标服务器IP, $3=目标速率(如40Gbps)

DEVICE=$1
TARGET_SERVER=${2:-"10.0.14.2"}
TARGET_RATE=${3:-"40Gbps"}

if [ -z "$DEVICE" ]; then
    echo "Usage: $0 <device_name> [target_server] [target_rate]"
    echo "Example: $0 rocep26s0f0 10.0.14.2 40Gbps"
    exit 1
fi

echo "[Background Traffic] Device: ${DEVICE}, Target: ${TARGET_SERVER}, Rate: ${TARGET_RATE}"

# 检查iperf3是否可用
if ! command -v iperf3 &> /dev/null; then
    echo "Error: iperf3 not found. Please install: sudo apt-get install iperf3"
    exit 1
fi

# 使用iperf3制造TCP流量 (模拟RDMA拥塞)
# 注意: 这是简化方案,真实场景应该用RDMA工具如ib_write_bw
while true; do
    iperf3 -c ${TARGET_SERVER} -t 10 -b ${TARGET_RATE} -B $(get_device_ip ${DEVICE}) 2>/dev/null || true
    sleep 1
done

# 辅助函数: 获取设备IP (需要根据你的环境调整)
get_device_ip() {
    local dev=$1
    # 假设设备名映射到eth接口
    # 这里需要根据实际环境修改
    case $dev in
        rocep26s0f0) echo "10.0.14.1" ;;
        rocep62s0f0) echo "10.0.14.1" ;;
        *) echo "10.0.14.1" ;;
    esac
}
