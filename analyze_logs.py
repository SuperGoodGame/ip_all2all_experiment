#!/usr/bin/env python3
"""
Log Analysis and Visualization Script for Mooncake Performance Evaluation

This script analyzes PUT and GET operation logs from multiple test scenarios,
extracts timing statistics, and generates comprehensive comparison charts.

Usage:
    python analyze_logs.py [--log-dir LOG_DIR] [--output-dir OUTPUT_DIR]
"""

import re
import os
import argparse
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass, field
import statistics

import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
import numpy as np

# Set style
sns.set_theme(style="whitegrid")
plt.rcParams['figure.figsize'] = (12, 8)
plt.rcParams['font.size'] = 10


@dataclass
class OperationStats:
    """Statistics for PUT or GET operations"""
    operation_type: str  # "PUT" or "GET"
    times_us: List[float] = field(default_factory=list)
    sizes_bytes: List[int] = field(default_factory=list)
    throughputs_gbps: List[float] = field(default_factory=list)
    
    # Track all operations including warm-up
    all_times_us: List[float] = field(default_factory=list)
    warmup_count: int = 10  # Skip first 10 operations
    
    def add_record(self, time_us: float, size_bytes: int, throughput_gbps: float):
        """Add a single operation record"""
        self.all_times_us.append(time_us)
        
        # Only include in statistics after warm-up period
        if len(self.all_times_us) > self.warmup_count:
            self.times_us.append(time_us)
            self.sizes_bytes.append(size_bytes)
            self.throughputs_gbps.append(throughput_gbps)
    
    def get_summary(self) -> Dict:
        """Calculate summary statistics (excluding warm-up operations)"""
        total_ops = len(self.all_times_us)
        skipped_ops = min(self.warmup_count, total_ops)
        
        if not self.times_us:
            return {
                'count': 0,
                'total_count': total_ops,
                'skipped_warmup': skipped_ops,
                'mean_time_us': 0,
                'median_time_us': 0,
                'std_time_us': 0,
                'min_time_us': 0,
                'max_time_us': 0,
                'mean_throughput_gbps': 0,
                'median_throughput_gbps': 0,
                'p95_time_us': 0,
                'p99_time_us': 0,
            }
        
        times_sorted = sorted(self.times_us)
        return {
            'count': len(self.times_us),
            'total_count': total_ops,
            'skipped_warmup': skipped_ops,
            'mean_time_us': statistics.mean(self.times_us),
            'median_time_us': statistics.median(self.times_us),
            'std_time_us': statistics.stdev(self.times_us) if len(self.times_us) > 1 else 0,
            'min_time_us': min(self.times_us),
            'max_time_us': max(self.times_us),
            'mean_throughput_gbps': statistics.mean(self.throughputs_gbps),
            'median_throughput_gbps': statistics.median(self.throughputs_gbps),
            'p95_time_us': times_sorted[int(len(times_sorted) * 0.95)] if len(times_sorted) > 0 else 0,
            'p99_time_us': times_sorted[int(len(times_sorted) * 0.99)] if len(times_sorted) > 0 else 0,
        }


@dataclass
class TestScenario:
    """Test scenario containing KV cache and All2All statistics"""
    name: str
    put_stats: OperationStats = field(default_factory=lambda: OperationStats("PUT"))
    get_stats: OperationStats = field(default_factory=lambda: OperationStats("GET"))
    batch_get_stats: OperationStats = field(default_factory=lambda: OperationStats("BATCH_GET"))
    all2all_stats: OperationStats = field(default_factory=lambda: OperationStats("ALL2ALL"))


def parse_log_file(log_path: Path) -> TestScenario:
    """
    Parse a log file and extract PUT/GET timing information
    
    Expected log formats:
    1. C++ client format:
       [EVAL] PUT key=xxx time_us=1234 size_bytes=567890 throughput_gbps=12.34
       [EVAL] GET key=xxx time_us=1234 size_bytes=567890 throughput_gbps=12.34
       [EVAL] BATCH_GET keys=1 time_us=1234 size_bytes=567890 throughput_gbps=12.34
    
    2. Python KV script format:
       [KV-0] Put iteration 0: key=..., size=32.00MB, time=349.86ms
       [KV-0] Get iteration 0: time=7.09ms
    """
    scenario_name = log_path.stem  # filename without extension
    scenario = TestScenario(name=scenario_name)
    
    # Regex patterns for C++ client format
    put_pattern = re.compile(
        r'\[EVAL\] PUT.*?time_us=(\d+\.?\d*)\s+size_bytes=(\d+)\s+throughput_gbps=(\d+\.?\d*)'
    )
    get_pattern = re.compile(
        r'\[EVAL\] GET.*?time_us=(\d+\.?\d*)\s+size_bytes=(\d+)\s+throughput_gbps=(\d+\.?\d*)'
    )
    batch_get_pattern = re.compile(
        r'\[EVAL\] BATCH_GET.*?time_us=(\d+\.?\d*)\s+size_bytes=(\d+)\s+throughput_gbps=(\d+\.?\d*)'
    )
    
    # Regex patterns for Python KV script format
    # [KV-0] Put iteration 0: key=..., size=32.00MB, time=349.86ms
    kv_put_pattern = re.compile(
        r'\[KV-\d+\]\s+Put\s+iteration\s+\d+:.*?size=([\d.]+)(MB|KB|GB),\s+time=([\d.]+)(ms|s)'
    )
    # [KV-0] Get iteration 0: time=7.09ms
    kv_get_pattern = re.compile(
        r'\[KV-\d+\]\s+Get\s+iteration\s+\d+:.*?time=([\d.]+)(ms|s)'
    )
    # [All2All-0] Iteration 10: 180.00MB transferred in 18.03ms
    all2all_pattern = re.compile(
        r'\[All2All-\d+\]\s+Iteration\s+\d+:\s+([\d.]+)(MB|KB|GB)\s+transferred\s+in\s+([\d.]+)(ms|s)'
    )
    
    def parse_size_to_bytes(size_val: float, unit: str) -> int:
        """Convert size with unit to bytes"""
        unit = unit.upper()
        if unit == 'GB':
            return int(size_val * 1024 * 1024 * 1024)
        elif unit == 'MB':
            return int(size_val * 1024 * 1024)
        elif unit == 'KB':
            return int(size_val * 1024)
        else:  # bytes
            return int(size_val)
    
    def parse_time_to_us(time_val: float, unit: str) -> float:
        """Convert time with unit to microseconds"""
        unit = unit.lower()
        if unit == 's':
            return time_val * 1000000
        elif unit == 'ms':
            return time_val * 1000
        else:  # us
            return time_val
    
    try:
        with open(log_path, 'r') as f:
            for line in f:
                # Try C++ client PUT pattern
                match = put_pattern.search(line)
                if match:
                    time_us = float(match.group(1))
                    size_bytes = int(match.group(2))
                    throughput_gbps = float(match.group(3))
                    scenario.put_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
                
                # Try C++ client BATCH_GET pattern
                match = batch_get_pattern.search(line)
                if match:
                    time_us = float(match.group(1))
                    size_bytes = int(match.group(2))
                    throughput_gbps = float(match.group(3))
                    scenario.batch_get_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
                
                # Try C++ client GET pattern
                match = get_pattern.search(line)
                if match:
                    time_us = float(match.group(1))
                    size_bytes = int(match.group(2))
                    throughput_gbps = float(match.group(3))
                    scenario.get_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
                
                # Try Python KV Put pattern
                match = kv_put_pattern.search(line)
                if match:
                    size_val = float(match.group(1))
                    size_unit = match.group(2)
                    time_val = float(match.group(3))
                    time_unit = match.group(4)
                    
                    size_bytes = parse_size_to_bytes(size_val, size_unit)
                    time_us = parse_time_to_us(time_val, time_unit)
                    
                    # Calculate throughput: (bytes * 8) / (us / 1000000) = Gbps
                    throughput_gbps = (size_bytes * 8.0) / (time_us / 1000000.0) / 1e9
                    
                    scenario.put_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
                
                # Try Python KV Get pattern
                match = kv_get_pattern.search(line)
                if match:
                    time_val = float(match.group(1))
                    time_unit = match.group(2)
                    
                    time_us = parse_time_to_us(time_val, time_unit)
                    
                    # For GET operations, size is typically 32MB (same as PUT)
                    size_bytes = 32 * 1024 * 1024
                    throughput_gbps = (size_bytes * 8.0) / (time_us / 1000000.0) / 1e9
                    
                    scenario.get_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
                
                # Try Python All2All pattern
                match = all2all_pattern.search(line)
                if match:
                    size_val = float(match.group(1))
                    size_unit = match.group(2)
                    time_val = float(match.group(3))
                    time_unit = match.group(4)
                    
                    size_bytes = parse_size_to_bytes(size_val, size_unit)
                    time_us = parse_time_to_us(time_val, time_unit)
                    
                    # Calculate throughput
                    throughput_gbps = (size_bytes * 8.0) / (time_us / 1000000.0) / 1e9
                    
                    scenario.all2all_stats.add_record(time_us, size_bytes, throughput_gbps)
                    continue
    
    except Exception as e:
        print(f"Error parsing {log_path}: {e}")
    
    return scenario


def collect_scenarios(log_dir: Path) -> List[TestScenario]:
    """Collect all test scenarios from log directory"""
    scenarios = []
    
    # Find all .log files
    log_files = sorted(log_dir.glob("*.log"))
    
    if not log_files:
        print(f"Warning: No .log files found in {log_dir}")
        return scenarios
    
    print(f"Found {len(log_files)} log files:")
    for log_file in log_files:
        print(f"  - {log_file.name}")
        scenario = parse_log_file(log_file)
        
        # Print summary
        put_summary = scenario.put_stats.get_summary()
        get_summary = scenario.get_stats.get_summary()
        batch_get_summary = scenario.batch_get_stats.get_summary()
        all2all_summary = scenario.all2all_stats.get_summary()
        
        print(f"    KV ops: PUT={put_summary['count']}, GET={get_summary['count']}, "
              f"BATCH_GET={batch_get_summary['count']}")
        print(f"    All2All ops: {all2all_summary['count']}")
        
        # Report skipped warm-up operations
        if put_summary['skipped_warmup'] > 0 or get_summary['skipped_warmup'] > 0 or all2all_summary['skipped_warmup'] > 0:
            print(f"    Skipped warm-up: PUT={put_summary['skipped_warmup']}, "
                  f"GET={get_summary['skipped_warmup']}, "
                  f"BATCH_GET={batch_get_summary['skipped_warmup']}, "
                  f"All2All={all2all_summary['skipped_warmup']}")
        
        if put_summary['count'] > 0 or get_summary['count'] > 0 or batch_get_summary['count'] > 0 or all2all_summary['count'] > 0:
            scenarios.append(scenario)
    
    return scenarios


def plot_latency_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot latency comparison across scenarios"""
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('Operation Latency Comparison', fontsize=16, fontweight='bold')
    
    # Prepare data
    scenario_names = [s.name for s in scenarios]
    
    # 1. Mean latency comparison
    ax = axes[0, 0]
    put_means = [s.put_stats.get_summary()['mean_time_us'] for s in scenarios]
    get_means = [s.get_stats.get_summary()['mean_time_us'] for s in scenarios]
    batch_get_means = [s.batch_get_stats.get_summary()['mean_time_us'] for s in scenarios]
    
    x = np.arange(len(scenario_names))
    width = 0.25
    
    ax.bar(x - width, put_means, width, label='PUT', alpha=0.8)
    ax.bar(x, get_means, width, label='GET', alpha=0.8)
    ax.bar(x + width, batch_get_means, width, label='BATCH_GET', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Mean Latency (μs)')
    ax.set_title('Mean Latency by Operation Type')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # 2. Median latency comparison
    ax = axes[0, 1]
    put_medians = [s.put_stats.get_summary()['median_time_us'] for s in scenarios]
    get_medians = [s.get_stats.get_summary()['median_time_us'] for s in scenarios]
    batch_get_medians = [s.batch_get_stats.get_summary()['median_time_us'] for s in scenarios]
    
    ax.bar(x - width, put_medians, width, label='PUT', alpha=0.8)
    ax.bar(x, get_medians, width, label='GET', alpha=0.8)
    ax.bar(x + width, batch_get_medians, width, label='BATCH_GET', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Median Latency (μs)')
    ax.set_title('Median Latency by Operation Type')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # 3. P95 and P99 latency for GET operations
    ax = axes[1, 0]
    get_p95 = [s.get_stats.get_summary()['p95_time_us'] for s in scenarios]
    get_p99 = [s.get_stats.get_summary()['p99_time_us'] for s in scenarios]
    
    ax.bar(x - width/2, get_p95, width, label='P95', alpha=0.8)
    ax.bar(x + width/2, get_p99, width, label='P99', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Latency (μs)')
    ax.set_title('GET Operation Tail Latency (P95/P99)')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # 4. Standard deviation (variability)
    ax = axes[1, 1]
    put_std = [s.put_stats.get_summary()['std_time_us'] for s in scenarios]
    get_std = [s.get_stats.get_summary()['std_time_us'] for s in scenarios]
    
    ax.bar(x - width/2, put_std, width, label='PUT', alpha=0.8)
    ax.bar(x + width/2, get_std, width, label='GET', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Standard Deviation (μs)')
    ax.set_title('Latency Variability (Std Dev)')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'latency_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: latency_comparison.png")
    plt.close()


def plot_throughput_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot throughput comparison across scenarios"""
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    fig.suptitle('Throughput Comparison', fontsize=16, fontweight='bold')
    
    scenario_names = [s.name for s in scenarios]
    x = np.arange(len(scenario_names))
    width = 0.35
    
    # 1. Mean throughput
    ax = axes[0]
    put_throughput = [s.put_stats.get_summary()['mean_throughput_gbps'] for s in scenarios]
    get_throughput = [s.get_stats.get_summary()['mean_throughput_gbps'] for s in scenarios]
    
    ax.bar(x - width/2, put_throughput, width, label='PUT', alpha=0.8)
    ax.bar(x + width/2, get_throughput, width, label='GET', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Mean Throughput (Gbps)')
    ax.set_title('Mean Throughput by Operation Type')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # 2. Median throughput
    ax = axes[1]
    put_median_throughput = [s.put_stats.get_summary()['median_throughput_gbps'] for s in scenarios]
    get_median_throughput = [s.get_stats.get_summary()['median_throughput_gbps'] for s in scenarios]
    
    ax.bar(x - width/2, put_median_throughput, width, label='PUT', alpha=0.8)
    ax.bar(x + width/2, get_median_throughput, width, label='GET', alpha=0.8)
    
    ax.set_xlabel('Test Scenario')
    ax.set_ylabel('Median Throughput (Gbps)')
    ax.set_title('Median Throughput by Operation Type')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=45, ha='right')
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'throughput_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: throughput_comparison.png")
    plt.close()


def normalize_scenario_name(name: str) -> str:
    """Convert scenario names to academic naming standard"""
    name_mapping = {
        'all2allunbalance_balance': 'Imbalanced-Dynamic',
        'all2allunbalance_baseline': 'Imbalanced-Static',
        'all2allB_balance': 'Balanced-Dynamic',
        'all2allB_baseline': 'Balanced-Static',
    }
    return name_mapping.get(name, name)


def plot_combined_metrics_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot combined PUT+GET metrics comparison across scenarios"""
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('Combined Metrics: KV Cache Operations (PUT + GET)', fontsize=16, fontweight='bold')
    
    scenario_names = [normalize_scenario_name(s.name) for s in scenarios]
    x = np.arange(len(scenario_names))
    width = 0.7
    
    # Calculate combined statistics for each scenario
    combined_stats = []
    for s in scenarios:
        put_sum = s.put_stats.get_summary()
        get_sum = s.get_stats.get_summary()
        
        # Combine latencies
        all_latencies = s.put_stats.times_us + s.get_stats.times_us
        all_throughputs = s.put_stats.throughputs_gbps + s.get_stats.throughputs_gbps
        
        if all_latencies:
            combined_stats.append({
                'mean_latency': statistics.mean(all_latencies),
                'median_latency': statistics.median(all_latencies),
                'mean_throughput': statistics.mean(all_throughputs) if all_throughputs else 0,
                'median_throughput': statistics.median(all_throughputs) if all_throughputs else 0,
                'total_ops': put_sum['count'] + get_sum['count']
            })
        else:
            combined_stats.append({
                'mean_latency': 0,
                'median_latency': 0,
                'mean_throughput': 0,
                'median_throughput': 0,
                'total_ops': 0
            })
    
    # 1. Mean Latency
    ax = axes[0, 0]
    mean_latencies = [s['mean_latency'] for s in combined_stats]
    bars = ax.bar(x, mean_latencies, width, alpha=0.8, color='steelblue')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Latency (μs)', fontsize=11)
    ax.set_title('KV Cache Mean Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    # Add value labels on bars
    for i, (bar, v) in enumerate(zip(bars, mean_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 2. Median Latency
    ax = axes[0, 1]
    median_latencies = [s['median_latency'] for s in combined_stats]
    bars = ax.bar(x, median_latencies, width, alpha=0.8, color='darkorange')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Latency (μs)', fontsize=11)
    ax.set_title('KV Cache Median Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 3. Mean Throughput
    ax = axes[1, 0]
    mean_throughputs = [s['mean_throughput'] for s in combined_stats]
    bars = ax.bar(x, mean_throughputs, width, alpha=0.8, color='seagreen')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Throughput (Gbps)', fontsize=11)
    ax.set_title('KV Cache Mean Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, mean_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    # 4. Median Throughput
    ax = axes[1, 1]
    median_throughputs = [s['median_throughput'] for s in combined_stats]
    bars = ax.bar(x, median_throughputs, width, alpha=0.8, color='mediumorchid')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Throughput (Gbps)', fontsize=11)
    ax.set_title('KV Cache Median Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'kv_cache_metrics_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: kv_cache_metrics_comparison.png")
    plt.close()


def plot_all2all_metrics_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot All2All metrics comparison across scenarios"""
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('Combined Metrics: All2All Communication', fontsize=16, fontweight='bold')
    
    scenario_names = [normalize_scenario_name(s.name) for s in scenarios]
    x = np.arange(len(scenario_names))
    width = 0.7
    
    # Calculate All2All statistics for each scenario
    all2all_stats = []
    for s in scenarios:
        summary = s.all2all_stats.get_summary()
        all2all_stats.append({
            'mean_latency': summary['mean_time_us'],
            'median_latency': summary['median_time_us'],
            'mean_throughput': summary['mean_throughput_gbps'],
            'median_throughput': summary['median_throughput_gbps'],
            'count': summary['count']
        })
    
    # 1. Mean Latency
    ax = axes[0, 0]
    mean_latencies = [s['mean_latency'] for s in all2all_stats]
    bars = ax.bar(x, mean_latencies, width, alpha=0.8, color='#9467bd')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Latency (μs)', fontsize=11)
    ax.set_title('All2All Mean Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, mean_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 2. Median Latency
    ax = axes[0, 1]
    median_latencies = [s['median_latency'] for s in all2all_stats]
    bars = ax.bar(x, median_latencies, width, alpha=0.8, color='#8c564b')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Latency (μs)', fontsize=11)
    ax.set_title('All2All Median Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 3. Mean Throughput
    ax = axes[1, 0]
    mean_throughputs = [s['mean_throughput'] for s in all2all_stats]
    bars = ax.bar(x, mean_throughputs, width, alpha=0.8, color='#e377c2')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Throughput (Gbps)', fontsize=11)
    ax.set_title('All2All Mean Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, mean_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    # 4. Median Throughput
    ax = axes[1, 1]
    median_throughputs = [s['median_throughput'] for s in all2all_stats]
    bars = ax.bar(x, median_throughputs, width, alpha=0.8, color='#bcbd22')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Throughput (Gbps)', fontsize=11)
    ax.set_title('All2All Median Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'all2all_metrics_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: all2all_metrics_comparison.png")
    plt.close()


def plot_overall_metrics_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot overall metrics comparison (KV + All2All) across scenarios"""
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('Combined Metrics: Overall System Performance (KV + All2All)', fontsize=16, fontweight='bold')
    
    scenario_names = [normalize_scenario_name(s.name) for s in scenarios]
    x = np.arange(len(scenario_names))
    width = 0.7
    
    # Calculate combined statistics for each scenario (KV + All2All)
    combined_stats = []
    for s in scenarios:
        put_sum = s.put_stats.get_summary()
        get_sum = s.get_stats.get_summary()
        all2all_sum = s.all2all_stats.get_summary()
        
        # Combine all latencies (KV + All2All operations)
        all_latencies = s.put_stats.times_us + s.get_stats.times_us + s.all2all_stats.times_us
        all_throughputs = s.put_stats.throughputs_gbps + s.get_stats.throughputs_gbps + s.all2all_stats.throughputs_gbps
        
        if all_latencies:
            combined_stats.append({
                'mean_latency': statistics.mean(all_latencies),
                'median_latency': statistics.median(all_latencies),
                'mean_throughput': statistics.mean(all_throughputs) if all_throughputs else 0,
                'median_throughput': statistics.median(all_throughputs) if all_throughputs else 0,
                'total_ops': put_sum['count'] + get_sum['count'] + all2all_sum['count']
            })
        else:
            combined_stats.append({
                'mean_latency': 0,
                'median_latency': 0,
                'mean_throughput': 0,
                'median_throughput': 0,
                'total_ops': 0
            })
    
    # 1. Mean Latency
    ax = axes[0, 0]
    mean_latencies = [s['mean_latency'] for s in combined_stats]
    bars = ax.bar(x, mean_latencies, width, alpha=0.8, color='#1f77b4')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Latency (μs)', fontsize=11)
    ax.set_title('Overall Mean Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, mean_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 2. Median Latency
    ax = axes[0, 1]
    median_latencies = [s['median_latency'] for s in combined_stats]
    bars = ax.bar(x, median_latencies, width, alpha=0.8, color='#ff7f0e')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Latency (μs)', fontsize=11)
    ax.set_title('Overall Median Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_latencies)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.0f}', ha='center', va='bottom', fontsize=9)
    
    # 3. Mean Throughput
    ax = axes[1, 0]
    mean_throughputs = [s['mean_throughput'] for s in combined_stats]
    bars = ax.bar(x, mean_throughputs, width, alpha=0.8, color='#2ca02c')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Mean Throughput (Gbps)', fontsize=11)
    ax.set_title('Overall Mean Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, mean_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    # 4. Median Throughput
    ax = axes[1, 1]
    median_throughputs = [s['median_throughput'] for s in combined_stats]
    bars = ax.bar(x, median_throughputs, width, alpha=0.8, color='#d62728')
    
    ax.set_xlabel('Scheduling Strategy', fontsize=11)
    ax.set_ylabel('Median Throughput (Gbps)', fontsize=11)
    ax.set_title('Overall Median Throughput', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(scenario_names, rotation=0, ha='center', fontsize=10)
    ax.grid(axis='y', alpha=0.3)
    
    for i, (bar, v) in enumerate(zip(bars, median_throughputs)):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + v*0.02, 
                   f'{v:.1f}', ha='center', va='bottom', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'overall_metrics_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: overall_metrics_comparison.png")
    plt.close()


def plot_nic_configuration_comparison(scenarios: List[TestScenario], output_dir: Path):
    """Plot comparison between different modes for same scenario"""
    # Group scenarios by scenario (doubleNIC, singleNIC)
    scenario_groups = {}
    
    for s in scenarios:
        # Parse scenario_mode format
        if '_' in s.name:
            parts = s.name.split('_')
            scenario = parts[0]  # doubleNIC or singleNIC
            mode = parts[1] if len(parts) > 1 else 'unknown'  # baseline or balance
            
            if scenario not in scenario_groups:
                scenario_groups[scenario] = {}
            scenario_groups[scenario][mode] = s
    
    if not scenario_groups:
        print("  ⚠ No scenarios found for comparison")
        return
    
    # Determine number of scenarios
    num_scenarios = len(scenario_groups)
    fig, axes = plt.subplots(num_scenarios, 2, figsize=(16, 6 * num_scenarios))
    
    # Handle single scenario case (axes won't be 2D)
    if num_scenarios == 1:
        axes = axes.reshape(1, -1)
    
    fig.suptitle('Baseline vs Balance Comparison by Scenario', 
                 fontsize=16, fontweight='bold')
    
    scenario_idx = 0
    for scenario_name, modes in sorted(scenario_groups.items()):
        if len(modes) < 2:
            # Not enough modes to compare
            axes[scenario_idx, 0].text(0.5, 0.5, f'{scenario_name}: Incomplete data', 
                                       ha='center', va='center', 
                                       transform=axes[scenario_idx, 0].transAxes)
            axes[scenario_idx, 1].text(0.5, 0.5, f'{scenario_name}: Incomplete data', 
                                       ha='center', va='center', 
                                       transform=axes[scenario_idx, 1].transAxes)
            scenario_idx += 1
            continue
        
        # Get mode names and sort them (baseline first, then balance)
        mode_names = sorted(modes.keys())
        categories = [f'{scenario_name}_{mode}' for mode in mode_names]
        
        x = np.arange(len(mode_names))
        width = 0.35
        
        # Mean latency comparison
        ax = axes[scenario_idx, 0]
        get_means = [modes[mode].get_stats.get_summary()['mean_time_us'] 
                     for mode in mode_names]
        
        colors = ['#ff7f0e' if 'baseline' in mode else '#2ca02c' 
                  for mode in mode_names]
        ax.bar(x, get_means, width, alpha=0.8, color=colors)
        ax.set_ylabel('Mean Latency (μs)')
        ax.set_title(f'{scenario_name}: Mean GET Latency')
        ax.set_xticks(x)
        ax.set_xticklabels(categories, rotation=15, ha='right')
        ax.grid(axis='y', alpha=0.3)
        
        # Add value labels on bars
        for i, v in enumerate(get_means):
            ax.text(i, v + v*0.02, f'{v:.1f}μs', ha='center', va='bottom', fontsize=9)
        
        # Median latency comparison
        ax = axes[scenario_idx, 1]
        get_medians = [modes[mode].get_stats.get_summary()['median_time_us'] 
                       for mode in mode_names]
        
        ax.bar(x, get_medians, width, alpha=0.8, color=colors)
        ax.set_ylabel('Median Latency (μs)')
        ax.set_title(f'{scenario_name}: Median GET Latency')
        ax.set_xticks(x)
        ax.set_xticklabels(categories, rotation=15, ha='right')
        ax.grid(axis='y', alpha=0.3)
        
        for i, v in enumerate(get_medians):
            ax.text(i, v + v*0.02, f'{v:.1f}μs', ha='center', va='bottom', fontsize=9)
        
        scenario_idx += 1
    
    plt.tight_layout()
    plt.savefig(output_dir / 'scenario_mode_comparison.png', dpi=300, bbox_inches='tight')
    print(f"  ✓ Saved: scenario_mode_comparison.png")
    plt.close()


def plot_latency_distribution(scenarios: List[TestScenario], output_dir: Path):
    """Plot latency distribution for each scenario"""
    for scenario in scenarios:
        if not scenario.get_stats.times_us and not scenario.put_stats.times_us:
            continue
        
        fig, axes = plt.subplots(1, 2, figsize=(16, 6))
        fig.suptitle(f'Latency Distribution - {scenario.name}', fontsize=14, fontweight='bold')
        
        # PUT distribution
        ax = axes[0]
        if scenario.put_stats.times_us:
            ax.hist(scenario.put_stats.times_us, bins=50, alpha=0.7, color='blue', edgecolor='black')
            ax.axvline(statistics.mean(scenario.put_stats.times_us), color='red', 
                      linestyle='--', linewidth=2, label=f'Mean: {statistics.mean(scenario.put_stats.times_us):.1f}μs')
            ax.axvline(statistics.median(scenario.put_stats.times_us), color='green', 
                      linestyle='--', linewidth=2, label=f'Median: {statistics.median(scenario.put_stats.times_us):.1f}μs')
        ax.set_xlabel('Latency (μs)')
        ax.set_ylabel('Frequency')
        ax.set_title('PUT Operation Latency Distribution')
        ax.legend()
        ax.grid(axis='y', alpha=0.3)
        
        # GET distribution
        ax = axes[1]
        if scenario.get_stats.times_us:
            ax.hist(scenario.get_stats.times_us, bins=50, alpha=0.7, color='green', edgecolor='black')
            ax.axvline(statistics.mean(scenario.get_stats.times_us), color='red', 
                      linestyle='--', linewidth=2, label=f'Mean: {statistics.mean(scenario.get_stats.times_us):.1f}μs')
            ax.axvline(statistics.median(scenario.get_stats.times_us), color='blue', 
                      linestyle='--', linewidth=2, label=f'Median: {statistics.median(scenario.get_stats.times_us):.1f}μs')
        ax.set_xlabel('Latency (μs)')
        ax.set_ylabel('Frequency')
        ax.set_title('GET Operation Latency Distribution')
        ax.legend()
        ax.grid(axis='y', alpha=0.3)
        
        plt.tight_layout()
        safe_name = scenario.name.replace('/', '_').replace(' ', '_')
        plt.savefig(output_dir / f'distribution_{safe_name}.png', dpi=300, bbox_inches='tight')
        print(f"  ✓ Saved: distribution_{safe_name}.png")
        plt.close()


def plot_time_series(scenarios: List[TestScenario], output_dir: Path):
    """Plot latency time series for each scenario"""
    for scenario in scenarios:
        if not scenario.get_stats.times_us and not scenario.put_stats.times_us:
            continue
        
        fig, axes = plt.subplots(2, 1, figsize=(16, 10))
        fig.suptitle(f'Latency Time Series - {scenario.name}', fontsize=14, fontweight='bold')
        
        # PUT time series
        ax = axes[0]
        if scenario.put_stats.times_us:
            ax.plot(scenario.put_stats.times_us, alpha=0.6, linewidth=0.5, color='blue')
            ax.axhline(statistics.mean(scenario.put_stats.times_us), color='red', 
                      linestyle='--', linewidth=2, label=f'Mean: {statistics.mean(scenario.put_stats.times_us):.1f}μs')
            ax.set_ylabel('Latency (μs)')
            ax.set_title('PUT Operation Latency Over Time')
            ax.legend()
            ax.grid(alpha=0.3)
        
        # GET time series
        ax = axes[1]
        if scenario.get_stats.times_us:
            ax.plot(scenario.get_stats.times_us, alpha=0.6, linewidth=0.5, color='green')
            ax.axhline(statistics.mean(scenario.get_stats.times_us), color='red', 
                      linestyle='--', linewidth=2, label=f'Mean: {statistics.mean(scenario.get_stats.times_us):.1f}μs')
            ax.set_xlabel('Operation Index')
            ax.set_ylabel('Latency (μs)')
            ax.set_title('GET Operation Latency Over Time')
            ax.legend()
            ax.grid(alpha=0.3)
        
        plt.tight_layout()
        safe_name = scenario.name.replace('/', '_').replace(' ', '_')
        plt.savefig(output_dir / f'timeseries_{safe_name}.png', dpi=300, bbox_inches='tight')
        print(f"  ✓ Saved: timeseries_{safe_name}.png")
        plt.close()


def generate_summary_table(scenarios: List[TestScenario], output_dir: Path):
    """Generate summary statistics table"""
    # Prepare data for CSV
    rows = []
    
    for scenario in scenarios:
        put_summary = scenario.put_stats.get_summary()
        get_summary = scenario.get_stats.get_summary()
        batch_get_summary = scenario.batch_get_stats.get_summary()
        
        # PUT stats
        if put_summary['count'] > 0:
            rows.append({
                'Scenario': scenario.name,
                'Operation': 'PUT',
                'Count': put_summary['count'],
                'Mean_Latency_us': f"{put_summary['mean_time_us']:.2f}",
                'Median_Latency_us': f"{put_summary['median_time_us']:.2f}",
                'Std_Latency_us': f"{put_summary['std_time_us']:.2f}",
                'Min_Latency_us': f"{put_summary['min_time_us']:.2f}",
                'Max_Latency_us': f"{put_summary['max_time_us']:.2f}",
                'P95_Latency_us': f"{put_summary['p95_time_us']:.2f}",
                'P99_Latency_us': f"{put_summary['p99_time_us']:.2f}",
                'Mean_Throughput_Gbps': f"{put_summary['mean_throughput_gbps']:.2f}",
                'Median_Throughput_Gbps': f"{put_summary['median_throughput_gbps']:.2f}",
            })
        
        # GET stats
        if get_summary['count'] > 0:
            rows.append({
                'Scenario': scenario.name,
                'Operation': 'GET',
                'Count': get_summary['count'],
                'Mean_Latency_us': f"{get_summary['mean_time_us']:.2f}",
                'Median_Latency_us': f"{get_summary['median_time_us']:.2f}",
                'Std_Latency_us': f"{get_summary['std_time_us']:.2f}",
                'Min_Latency_us': f"{get_summary['min_time_us']:.2f}",
                'Max_Latency_us': f"{get_summary['max_time_us']:.2f}",
                'P95_Latency_us': f"{get_summary['p95_time_us']:.2f}",
                'P99_Latency_us': f"{get_summary['p99_time_us']:.2f}",
                'Mean_Throughput_Gbps': f"{get_summary['mean_throughput_gbps']:.2f}",
                'Median_Throughput_Gbps': f"{get_summary['median_throughput_gbps']:.2f}",
            })
        
        # BATCH_GET stats
        if batch_get_summary['count'] > 0:
            rows.append({
                'Scenario': scenario.name,
                'Operation': 'BATCH_GET',
                'Count': batch_get_summary['count'],
                'Mean_Latency_us': f"{batch_get_summary['mean_time_us']:.2f}",
                'Median_Latency_us': f"{batch_get_summary['median_time_us']:.2f}",
                'Std_Latency_us': f"{batch_get_summary['std_time_us']:.2f}",
                'Min_Latency_us': f"{batch_get_summary['min_time_us']:.2f}",
                'Max_Latency_us': f"{batch_get_summary['max_time_us']:.2f}",
                'P95_Latency_us': f"{batch_get_summary['p95_time_us']:.2f}",
                'P99_Latency_us': f"{batch_get_summary['p99_time_us']:.2f}",
                'Mean_Throughput_Gbps': f"{batch_get_summary['mean_throughput_gbps']:.2f}",
                'Median_Throughput_Gbps': f"{batch_get_summary['median_throughput_gbps']:.2f}",
            })
    
    df = pd.DataFrame(rows)
    
    # Save to CSV
    csv_path = output_dir / 'summary_statistics.csv'
    df.to_csv(csv_path, index=False)
    print(f"  ✓ Saved: summary_statistics.csv")
    
    # Also save as formatted text
    txt_path = output_dir / 'summary_statistics.txt'
    with open(txt_path, 'w') as f:
        f.write("=" * 120 + "\n")
        f.write("MOONCAKE PERFORMANCE EVALUATION - SUMMARY STATISTICS\n")
        f.write("=" * 120 + "\n\n")
        f.write(df.to_string(index=False))
        f.write("\n\n")
    print(f"  ✓ Saved: summary_statistics.txt")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze Mooncake performance logs and generate visualization'
    )
    parser.add_argument(
        '--log-dir',
        type=str,
        default='evalData',
        help='Directory containing log files (default: evalData)'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default='/home/jiahuawang/test/myfile/all_to_all/result',
        help='Directory to save output charts (default: /home/jiahuawang/test/myfile/all_to_all/result)'
    )
    
    args = parser.parse_args()
    
    # Resolve paths
    script_dir = Path(__file__).parent
    log_dir = (script_dir / args.log_dir).resolve()
    output_dir = (script_dir / args.output_dir).resolve()
    
    print("=" * 80)
    print("MOONCAKE LOG ANALYSIS AND VISUALIZATION")
    print("=" * 80)
    print(f"Log directory: {log_dir}")
    print(f"Output directory: {output_dir}")
    print()
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Collect scenarios
    print("Collecting test scenarios...")
    scenarios = collect_scenarios(log_dir)
    
    if not scenarios:
        print("Error: No valid scenarios found. Please check log directory.")
        return
    
    print(f"\nFound {len(scenarios)} valid scenarios:")
    for s in scenarios:
        print(f"  - {s.name}")
    print()
    
    # Generate visualizations
    print("Generating visualizations...")
    
    plot_latency_comparison(scenarios, output_dir)
    plot_throughput_comparison(scenarios, output_dir)
    plot_nic_configuration_comparison(scenarios, output_dir)  # Scenario-Mode comparison
    plot_latency_distribution(scenarios, output_dir)
    plot_time_series(scenarios, output_dir)
    
    # Generate three versions of combined metrics charts
    print("\nGenerating combined metrics charts...")
    plot_combined_metrics_comparison(scenarios, output_dir)  # KV Cache only (PUT + GET)
    plot_all2all_metrics_comparison(scenarios, output_dir)   # All2All only (placeholder)
    plot_overall_metrics_comparison(scenarios, output_dir)   # Overall (KV + All2All)
    
    generate_summary_table(scenarios, output_dir)
    
    print()
    print("=" * 80)
    print("✓ Analysis complete! Results saved to:", output_dir)
    print("=" * 80)


if __name__ == '__main__':
    main()
