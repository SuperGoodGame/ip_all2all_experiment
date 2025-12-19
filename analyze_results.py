#!/usr/bin/env python3
"""
分析评估结果 - 从日志中提取性能指标并生成对比报告
"""

import re
import sys
import argparse
from pathlib import Path
from collections import defaultdict
import statistics

import numpy as np
import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt


def parse_log_file(log_path):
    """解析日志文件,提取关键指标"""
    metrics = {
        'put_latencies': [],
        'put_throughputs': [],
        'device_selections': defaultdict(int),
        'device_traffic': defaultdict(int),
        'all2all_stats': [],
        'kv_stats': []
    }
    
    with open(log_path) as f:
        for line in f:
            # 解析 PUT 延迟和吞吐量
            if '[EVAL] PUT' in line:
                match = re.search(r'time_us=(\d+).*size_bytes=(\d+).*throughput_gbps=([\d.]+)', line)
                if match:
                    latency_us = int(match.group(1))
                    size_bytes = int(match.group(2))
                    throughput_gbps = float(match.group(3))
                    metrics['put_latencies'].append(latency_us)
                    metrics['put_throughputs'].append(throughput_gbps)
            
            # 解析设备选择
            if '[EVAL] LOCAL_DEVICE_SELECTED' in line:
                match = re.search(r'device=(\S+).*device_id=(\d+).*transfer_size=(\d+)', line)
                if match:
                    device_name = match.group(1)
                    transfer_size = int(match.group(3))
                    metrics['device_selections'][device_name] += 1
                    metrics['device_traffic'][device_name] += transfer_size
            
            # 解析 Baseline 标记
            if '[EVAL-BASELINE] Static selection' in line:
                match = re.search(r'device_id=(\d+)', line)
                if match:
                    metrics['device_selections'][f'device_{match.group(1)}'] += 1
            
            # 解析 All2All 统计
            if '[All2All-' in line and 'MB transferred' in line:
                match = re.search(r'(\d+\.?\d*)MB.*in ([\d.]+)ms', line)
                if match:
                    mb = float(match.group(1))
                    ms = float(match.group(2))
                    metrics['all2all_stats'].append({'size_mb': mb, 'time_ms': ms})
            
            # 解析 KV 统计
            if '[KV-' in line and 'Put iteration' in line:
                match = re.search(r'size=([\d.]+)MB.*time=([\d.]+)ms', line)
                if match:
                    mb = float(match.group(1))
                    ms = float(match.group(2))
                    metrics['kv_stats'].append({'size_mb': mb, 'time_ms': ms})
    
    return metrics


def print_statistics(name, metrics):
    """打印统计信息"""
    print(f"\n{'='*80}")
    print(f"{name} Statistics")
    print(f"{'='*80}")
    
    if metrics['put_latencies']:
        latencies = np.array(metrics['put_latencies'])
        print(f"\nPUT Latency (microseconds):")
        print(f"  Count:   {len(latencies)}")
        print(f"  Mean:    {np.mean(latencies):.2f}")
        print(f"  Median:  {np.median(latencies):.2f}")
        print(f"  Std:     {np.std(latencies):.2f}")
        print(f"  Min:     {np.min(latencies):.2f}")
        print(f"  Max:     {np.max(latencies):.2f}")
        print(f"  P95:     {np.percentile(latencies, 95):.2f}")
        print(f"  P99:     {np.percentile(latencies, 99):.2f}")
    
    if metrics['put_throughputs']:
        throughputs = np.array(metrics['put_throughputs'])
        print(f"\nPUT Throughput (Gbps):")
        print(f"  Mean:    {np.mean(throughputs):.3f}")
        print(f"  Median:  {np.median(throughputs):.3f}")
        print(f"  Min:     {np.min(throughputs):.3f}")
        print(f"  Max:     {np.max(throughputs):.3f}")
    
    if metrics['device_selections']:
        print(f"\nDevice Selection Count:")
        total_selections = sum(metrics['device_selections'].values())
        for device, count in sorted(metrics['device_selections'].items()):
            percentage = (count / total_selections * 100) if total_selections > 0 else 0
            print(f"  {device:20s}: {count:6d} times ({percentage:5.1f}%)")
    
    if metrics['device_traffic']:
        print(f"\nDevice Traffic Distribution:")
        total_traffic = sum(metrics['device_traffic'].values())
        traffic_list = []
        for device, bytes_count in sorted(metrics['device_traffic'].items()):
            gb = bytes_count / (1024**3)
            percentage = (bytes_count / total_traffic * 100) if total_traffic > 0 else 0
            print(f"  {device:20s}: {gb:8.2f} GB ({percentage:5.1f}%)")
            traffic_list.append(bytes_count)
        
        if len(traffic_list) > 1:
            traffic_std = np.std(traffic_list) / (1024**3)
            traffic_cv = np.std(traffic_list) / np.mean(traffic_list) if np.mean(traffic_list) > 0 else 0
            print(f"\n  Traffic Std Dev: {traffic_std:.2f} GB")
            print(f"  Coefficient of Variation: {traffic_cv:.3f} (lower = more balanced)")


def compare_results(baseline_metrics, monitor_metrics):
    """对比两组结果"""
    print(f"\n{'='*80}")
    print("COMPARISON: Monitor vs Baseline")
    print(f"{'='*80}")
    
    if baseline_metrics['put_latencies'] and monitor_metrics['put_latencies']:
        baseline_avg = np.mean(baseline_metrics['put_latencies'])
        monitor_avg = np.mean(monitor_metrics['put_latencies'])
        improvement = (baseline_avg - monitor_avg) / baseline_avg * 100
        
        print(f"\nLatency Improvement:")
        print(f"  Baseline Avg: {baseline_avg:.2f} us")
        print(f"  Monitor Avg:  {monitor_avg:.2f} us")
        print(f"  Improvement:  {improvement:+.2f}%")
        
        if improvement > 0:
            print(f"  ✓ Monitor is FASTER by {improvement:.1f}%")
        else:
            print(f"  ✗ Monitor is SLOWER by {abs(improvement):.1f}%")
    
    # 对比负载均衡
    if baseline_metrics['device_traffic'] and monitor_metrics['device_traffic']:
        baseline_traffic = list(baseline_metrics['device_traffic'].values())
        monitor_traffic = list(monitor_metrics['device_traffic'].values())
        
        if len(baseline_traffic) > 1 and len(monitor_traffic) > 1:
            baseline_cv = np.std(baseline_traffic) / np.mean(baseline_traffic)
            monitor_cv = np.std(monitor_traffic) / np.mean(monitor_traffic)
            
            print(f"\nLoad Balancing (Coefficient of Variation):")
            print(f"  Baseline CV: {baseline_cv:.3f}")
            print(f"  Monitor CV:  {monitor_cv:.3f}")
            
            if monitor_cv < baseline_cv:
                improvement = (baseline_cv - monitor_cv) / baseline_cv * 100
                print(f"  ✓ Monitor is {improvement:.1f}% more balanced")
            else:
                decline = (monitor_cv - baseline_cv) / baseline_cv * 100
                print(f"  ✗ Monitor is {decline:.1f}% less balanced")


def plot_comparison(baseline_metrics, monitor_metrics, output_path):
    """绘制对比图表"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # 1. 延迟分布直方图
    if baseline_metrics['put_latencies'] and monitor_metrics['put_latencies']:
        axes[0, 0].hist([baseline_metrics['put_latencies'], monitor_metrics['put_latencies']], 
                       bins=50, alpha=0.6, label=['Baseline', 'Monitor'])
        axes[0, 0].set_xlabel('Latency (us)')
        axes[0, 0].set_ylabel('Frequency')
        axes[0, 0].set_title('PUT Latency Distribution')
        axes[0, 0].legend()
        axes[0, 0].grid(alpha=0.3)
    
    # 2. 延迟 CDF
    if baseline_metrics['put_latencies'] and monitor_metrics['put_latencies']:
        axes[0, 1].hist([baseline_metrics['put_latencies'], monitor_metrics['put_latencies']], 
                       bins=100, cumulative=True, density=True, histtype='step', 
                       linewidth=2, label=['Baseline', 'Monitor'])
        axes[0, 1].set_xlabel('Latency (us)')
        axes[0, 1].set_ylabel('CDF')
        axes[0, 1].set_title('PUT Latency CDF')
        axes[0, 1].legend()
        axes[0, 1].grid(alpha=0.3)
    
    # 3. 设备流量分布
    if baseline_metrics['device_traffic'] and monitor_metrics['device_traffic']:
        devices = sorted(set(list(baseline_metrics['device_traffic'].keys()) + 
                           list(monitor_metrics['device_traffic'].keys())))
        baseline_gb = [baseline_metrics['device_traffic'].get(d, 0) / (1024**3) for d in devices]
        monitor_gb = [monitor_metrics['device_traffic'].get(d, 0) / (1024**3) for d in devices]
        
        x = np.arange(len(devices))
        width = 0.35
        axes[1, 0].bar(x - width/2, baseline_gb, width, label='Baseline', alpha=0.8)
        axes[1, 0].bar(x + width/2, monitor_gb, width, label='Monitor', alpha=0.8)
        axes[1, 0].set_xlabel('Device')
        axes[1, 0].set_ylabel('Traffic (GB)')
        axes[1, 0].set_title('Device Traffic Distribution')
        axes[1, 0].set_xticks(x)
        axes[1, 0].set_xticklabels([d.split('/')[-1] for d in devices], rotation=45, ha='right')
        axes[1, 0].legend()
        axes[1, 0].grid(alpha=0.3, axis='y')
    
    # 4. 吞吐量时间序列
    if baseline_metrics['put_throughputs'] and monitor_metrics['put_throughputs']:
        axes[1, 1].plot(baseline_metrics['put_throughputs'], alpha=0.7, label='Baseline')
        axes[1, 1].plot(monitor_metrics['put_throughputs'], alpha=0.7, label='Monitor')
        axes[1, 1].set_xlabel('Transfer #')
        axes[1, 1].set_ylabel('Throughput (Gbps)')
        axes[1, 1].set_title('PUT Throughput Over Time')
        axes[1, 1].legend()
        axes[1, 1].grid(alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"\n📊 Plot saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Analyze evaluation results')
    parser.add_argument('baseline_log', help='Path to baseline log file')
    parser.add_argument('monitor_log', help='Path to monitor log file')
    parser.add_argument('--output', '-o', default='evaluation_comparison.png',
                       help='Output plot filename')
    
    args = parser.parse_args()
    
    print("Analyzing evaluation results...")
    print(f"Baseline: {args.baseline_log}")
    print(f"Monitor:  {args.monitor_log}")
    
    # 解析日志
    baseline_metrics = parse_log_file(args.baseline_log)
    monitor_metrics = parse_log_file(args.monitor_log)
    
    # 打印统计
    print_statistics("BASELINE", baseline_metrics)
    print_statistics("MONITOR", monitor_metrics)
    
    # 对比结果
    compare_results(baseline_metrics, monitor_metrics)
    
    # 绘制图表
    plot_comparison(baseline_metrics, monitor_metrics, args.output)
    
    print(f"\n{'='*80}")
    print("Analysis complete!")
    print(f"{'='*80}\n")


if __name__ == '__main__':
    main()
