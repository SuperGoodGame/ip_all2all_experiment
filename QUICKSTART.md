# 快速开始指南

## 配置问题修复说明

### 问题
之前的代码中使用了错误的配置参数：
```python
# ❌ 错误的配置
lmcache_config = LMCacheEngineConfig(
    remote=True,
    remote_connector="mooncakestore",  # 这个参数不存在！
    ...
)
```

### 解决方案
使用正确的 `remote_url` 参数：
```python
# ✅ 正确的配置
lmcache_config = LMCacheEngineConfig(
    remote_url="mooncakestore://127.0.0.1:50051",  # 正确格式
    remote_serde="naive",
    extra_config={
        "save_chunk_meta": False,  # 添加这个参数以获得更好性能
        ...
    }
)
```

## 关键配置参数说明

### remote_url
- **格式**: `mooncakestore://host:port`
- **作用**: 指定 Mooncake master server 的地址
- **示例**: `"mooncakestore://127.0.0.1:50051"`

### save_chunk_meta
- **类型**: `bool`
- **位置**: `extra_config` 中
- **推荐值**: `False`
- **说明**: 
  - `False`: 使用零拷贝模式（batch_get_into/put_from），性能更好
  - `True`: 在远程存储元数据（batch_get_buffer/put_parts），兼容性更好

### 完整配置参考

参考你的 YAML 文件格式：

```yaml
# example_mooncake_config.yaml
chunk_size: 256
local_cpu: False
remote_url: "mooncakestore://127.0.0.1:50051"
remote_serde: "naive"

extra_config:
  local_hostname: "localhost:12345"
  metadata_server: "http://127.0.0.1:8080/metadata"
  protocol: "tcp"
  device_name: ""
  master_server_address: "127.0.0.1:50051"
  global_segment_size: 3355443200
  local_buffer_size: 1073741824
  transfer_timeout: 5
  save_chunk_meta: False  # 重要！
```

## 测试步骤

### 1. 启动 Mooncake Master Server

```bash
cd /home/jiahuawang/test/Mooncake
./build/mooncake-transfer-engine/bin/mooncake_master_server \
    --metadata_server http://127.0.0.1:8080/metadata
```

### 2. 设置环境变量

```bash
export PROTOCOL="tcp"
export DEVICE_NAME=""
export MC_METADATA_SERVER="http://127.0.0.1:8080/metadata"
export MASTER_SERVER="127.0.0.1:50051"
export RUN_DURATION="30"
```

### 3. 运行测试

```bash
cd /home/jiahuawang/test/myfile/all_to_all

# 使用修复后的 Connector 版本
torchrun --nproc_per_node=2 mixed_all2all_kv_connector.py
```

### 4. 预期输出

```
================================================================================
Mixed All2All and KV Cache Test (with LMCache MooncakeConnector)
================================================================================
[Main-0] Distributed setup complete: rank=0/2, device=cuda:0
[Main-0] Starting worker threads...
[All2All-0] Worker started
[KV-0] Setting up MooncakeConnector...
[KV-0] MooncakeConnector using optimized mode
[KV-0] MooncakeConnector setup completed
[KV-0] Worker started
[All2All-0] Iteration 10: 75.50MB transferred in 15.20ms
[KV-0] Put iteration 10: key=test_model|KV_2LTD|hash_r0_i10|0..., size=16.00MB, time=8.50ms
[KV-0] Get iteration 10: time=6.20ms
```

## 配置参数对照表

| 参数名 | Python 代码 | YAML 文件 | 环境变量 |
|--------|-------------|-----------|----------|
| Remote URL | `remote_url=` | `remote_url:` | `LMCACHE_REMOTE_URL` |
| 序列化方式 | `remote_serde=` | `remote_serde:` | `LMCACHE_REMOTE_SERDE` |
| 本地主机 | `extra_config["local_hostname"]` | `extra_config.local_hostname` | `LOCAL_HOSTNAME` |
| Master 地址 | `extra_config["master_server_address"]` | `extra_config.master_server_address` | `MASTER_SERVER` |
| 保存元数据 | `extra_config["save_chunk_meta"]` | `extra_config.save_chunk_meta` | - |

## 性能调优建议

### 1. 内存配置
```yaml
extra_config:
  global_segment_size: 6400000000  # 6GB（增加全局段）
  local_buffer_size: 2147483648    # 2GB（增加本地缓冲）
```

### 2. 超时配置
```yaml
extra_config:
  transfer_timeout: 10  # 增加超时时间（秒）
```

### 3. RDMA 配置（如果硬件支持）
```yaml
extra_config:
  protocol: "rdma"
  device_name: "rocep26s0f0,rocep62s0f0"
```

## 常见错误及解决

### 错误 1: `__init__() got an unexpected keyword argument 'remote_connector'`
**原因**: 使用了不存在的配置参数
**解决**: 使用 `remote_url` 代替 `remote_connector`

### 错误 2: `Invalid remote storage url`
**原因**: `remote_url` 格式不正确
**解决**: 使用正确格式 `mooncakestore://host:port`

### 错误 3: 性能不佳
**原因**: 使用了 `save_chunk_meta: True`
**解决**: 设置 `save_chunk_meta: False` 以启用零拷贝模式

## 验证配置是否正确

运行以下 Python 代码验证配置：

```python
from lmcache.v1.config import LMCacheEngineConfig

# 测试配置
config = LMCacheEngineConfig(
    chunk_size=256,
    local_cpu=False,
    remote_url="mooncakestore://127.0.0.1:50051",
    remote_serde="naive",
    extra_config={
        "save_chunk_meta": False,
    }
)

print("配置创建成功！")
print(f"Remote URL: {config.remote_url}")
print(f"Remote Serde: {config.remote_serde}")
print(f"Extra Config: {config.extra_config}")
```

如果没有报错，说明配置正确！
