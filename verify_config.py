#!/usr/bin/env python3
"""
验证 LMCache 配置是否正确
"""

import sys
sys.path.insert(0, '/home/jiahuawang/test/LMCache')

def test_config_creation():
    """测试配置创建"""
    print("=" * 60)
    print("测试 1: LMCache 配置创建")
    print("=" * 60)
    
    try:
        from lmcache.v1.config import LMCacheEngineConfig
        
        config = LMCacheEngineConfig(
            chunk_size=256,
            local_cpu=False,
            remote_url="mooncakestore://127.0.0.1:50051",
            remote_serde="naive",
            extra_config={
                "local_hostname": "localhost:12345",
                "metadata_server": "http://127.0.0.1:8080/metadata",
                "protocol": "tcp",
                "device_name": "",
                "master_server_address": "127.0.0.1:50051",
                "global_segment_size": 3200 * 1024 * 1024,
                "local_buffer_size": 512 * 1024 * 1024,
                "transfer_timeout": 5,
                "save_chunk_meta": False,
            }
        )
        
        print("✅ 配置创建成功！")
        print(f"  - chunk_size: {config.chunk_size}")
        print(f"  - local_cpu: {config.local_cpu}")
        print(f"  - remote_url: {config.remote_url}")
        print(f"  - remote_serde: {config.remote_serde}")
        print(f"  - extra_config keys: {list(config.extra_config.keys())}")
        print()
        return True
        
    except Exception as e:
        print(f"❌ 配置创建失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_mooncake_import():
    """测试 Mooncake 导入"""
    print("=" * 60)
    print("测试 2: Mooncake 模块导入")
    print("=" * 60)
    
    try:
        # sys.path.insert(0, '/home/jiahuawang/test/Mooncake/mooncake-wheel')
        from mooncake.store import MooncakeDistributedStore, ReplicateConfig
        
        print("✅ Mooncake 导入成功！")
        print(f"  - MooncakeDistributedStore: {MooncakeDistributedStore}")
        print(f"  - ReplicateConfig: {ReplicateConfig}")
        print()
        return True
        
    except Exception as e:
        print(f"❌ Mooncake 导入失败: {e}")
        return False


def test_connector_import():
    """测试 MooncakeConnector 导入"""
    print("=" * 60)
    print("测试 3: MooncakeConnector 导入")
    print("=" * 60)
    
    try:
        from lmcache.v1.storage_backend.connector.mooncakestore_connector import (
            MooncakestoreConnector,
            MooncakeStoreConfig,
        )
        
        print("✅ MooncakeConnector 导入成功！")
        print(f"  - MooncakestoreConnector: {MooncakestoreConnector}")
        print(f"  - MooncakeStoreConfig: {MooncakeStoreConfig}")
        print()
        return True
        
    except Exception as e:
        print(f"❌ MooncakeConnector 导入失败: {e}")
        return False


def test_memory_management():
    """测试内存管理和 Metadata 配置"""
    print("=" * 60)
    print("测试 4: 内存管理、Metadata 和 CacheEngineKey")
    print("=" * 60)
    
    try:
        from lmcache.v1.memory_management import MemoryFormat
        from lmcache.config import LMCacheEngineMetadata
        from lmcache.utils import CacheEngineKey
        import torch
        
        # 测试 MemoryFormat
        print("✅ MemoryFormat 导入成功！")
        print(f"  - MemoryFormat.KV_2LTD: {MemoryFormat.KV_2LTD}")
        
        # 测试 LMCacheEngineMetadata 创建
        metadata = LMCacheEngineMetadata(
            model_name="test_model",
            world_size=2,
            worker_id=0,
            fmt="KV_2LTD",
            kv_dtype=torch.float16,
            kv_shape=(32, 2, 256, 8, 128),
        )
        
        print("✅ LMCacheEngineMetadata 创建成功！")
        print(f"  - model_name: {metadata.model_name}")
        print(f"  - world_size: {metadata.world_size}")
        print(f"  - fmt: {metadata.fmt}")
        
        # 测试 CacheEngineKey 创建
        key = CacheEngineKey(
            fmt="KV_2LTD",
            model_name="test_model",
            world_size=2,
            worker_id=0,
            chunk_hash=12345,
        )
        
        print("✅ CacheEngineKey 创建成功！")
        print(f"  - fmt: {key.fmt}")
        print(f"  - model_name: {key.model_name}")
        print(f"  - chunk_hash: {key.chunk_hash}")
        print(f"  - to_string(): {key.to_string()}")
        print()
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_yaml_config():
    """测试从 YAML 加载配置"""
    print("=" * 60)
    print("测试 5: 从 YAML 文件加载配置")
    print("=" * 60)
    
    try:
        import yaml
        from lmcache.v1.config import LMCacheEngineConfig
        
        yaml_content = """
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
  save_chunk_meta: False
"""
        
        config_dict = yaml.safe_load(yaml_content)
        config = LMCacheEngineConfig(**config_dict)
        
        print("✅ YAML 配置加载成功！")
        print(f"  - remote_url: {config.remote_url}")
        print(f"  - save_chunk_meta: {config.extra_config.get('save_chunk_meta')}")
        print()
        return True
        
    except Exception as e:
        print(f"❌ YAML 配置加载失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """运行所有测试"""
    print("\n")
    print("🔍 LMCache Mooncake 配置验证工具")
    print("=" * 60)
    print()
    
    results = []
    
    # 运行测试
    results.append(("配置创建", test_config_creation()))
    results.append(("Mooncake 导入", test_mooncake_import()))
    results.append(("Connector 导入", test_connector_import()))
    results.append(("内存管理", test_memory_management()))
    results.append(("YAML 配置", test_yaml_config()))
    
    # 总结
    print("=" * 60)
    print("测试总结")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{status} - {name}")
    
    print()
    print(f"总计: {passed}/{total} 测试通过")
    
    if passed == total:
        print()
        print("🎉 所有测试通过！配置正确，可以运行 mixed_all2all_kv_connector.py")
        return 0
    else:
        print()
        print("⚠️  部分测试失败，请检查配置和依赖")
        return 1


if __name__ == "__main__":
    sys.exit(main())
