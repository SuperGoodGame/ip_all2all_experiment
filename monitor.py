# rdma_monitor.py
import time
import sys
import os

def bytes_to_gbit(byte_val):
    """将字节转换为 Gbit"""
    return (byte_val * 8) / (1024 ** 3)

def get_rdma_counters(device_name):
    """
    从 sysfs 读取 RDMA 硬件计数器。
    注意：RDMA 计数器单位是 4 字节！
    """
    # RDMA 计数器路径 (假设都在 port 1)
    base_path = f"/sys/class/infiniband/{device_name}/ports/1/counters/"
    
    # 计数器文件名
    xmit_file = os.path.join(base_path, "port_xmit_data")
    recv_file = os.path.join(base_path, "port_rcv_data")

    bytes_sent = 0
    bytes_recv = 0

    try:
        # 读取发送计数器
        with open(xmit_file, 'r') as f:
            # 乘以 4，因为单位是 4 字节 (dword)
            bytes_sent = int(f.read().strip()) * 4 
            
        # 读取接收计数器
        with open(recv_file, 'r') as f:
            # 乘以 4
            bytes_recv = int(f.read().strip()) * 4
            
    except FileNotFoundError:
        print(f"错误: 找不到 {device_name} 的计数器文件。请确认设备名正确。", file=sys.stderr)
        return None
    except Exception as e:
        print(f"读取 {device_name} 计数器时出错: {e}", file=sys.stderr)
        return None

    return {"bytes_sent": bytes_sent, "bytes_recv": bytes_recv}

def main(devices_to_monitor):
    """
    devices_to_monitor: 要监控的 RDMA 设备列表, e.g., ['rocep26s0f0', 'rocep62s0f0']
    """
    if not devices_to_monitor:
        print("错误: 请提供至少一个 RDMA 设备名称。")
        print("提示: 设备名可能类似 rocep26s0f0, rocep62s0f0")
        print("用法: python3 rdma_monitor.py rocep26s0f0 rocep62s0f0")
        sys.exit(1)

    print(f"--- 正在启动 RDMA 硬件监视器 ---")
    print(f"监控对象: {', '.join(devices_to_monitor)}")
    print("时间\t\t设备名\t\t发送 (Gbit/s)\t接收 (Gbit/s)")
    print("-" * 60)

    last_counters = {}
    for dev in devices_to_monitor:
        last_counters[dev] = get_rdma_counters(dev)

    last_time = time.time()

    try:
        while True:
            time.sleep(0.1) # 每秒抓取一次
            current_time = time.time()
            time_delta = current_time - last_time

            for dev in devices_to_monitor:
                current_stats = get_rdma_counters(dev)
                last_stats = last_counters.get(dev)

                if current_stats is None or last_stats is None:
                    continue # 跳过无法读取或第一次循环的设备

                # 计算这一秒内的流量增量
                bytes_sent_delta = current_stats["bytes_sent"] - last_stats["bytes_sent"]
                bytes_recv_delta = current_stats["bytes_recv"] - last_stats["bytes_recv"]

                # 换算成 Gbit/s
                gbit_sent_per_sec = bytes_to_gbit(bytes_sent_delta) / time_delta
                gbit_recv_per_sec = bytes_to_gbit(bytes_recv_delta) / time_delta

                # 打印格式化
                timestamp = time.strftime("%H:%M:%S", time.localtime(current_time))
                print(
                    f"{timestamp}\t{dev}\t{gbit_sent_per_sec: .4f}\t\t{gbit_recv_per_sec: .4f}"
                )
                
                # 更新上一次的计数值
                last_counters[dev] = current_stats
            
            last_time = current_time

    except KeyboardInterrupt:
        print("\n监视器已停止。")

if __name__ == "__main__":
    # 从命令行参数读取要监控的 RDMA 设备名称
    devices = sys.argv[1:]
    main(devices)