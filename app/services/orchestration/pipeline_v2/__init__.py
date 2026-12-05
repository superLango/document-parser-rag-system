"""V2 解析流水线接入（pipeline_v2）。

平台侧职责：
- 把 V2 pipeline（模型服务器 :18080）挂到现有 document/run 模型上；
- 词表 / 特殊要求配置的落库、版本快照与页面查询；
- 结果投影：V2 `{标准信息, 检测项目}` → 平台 `V2RunResult` / 旧一站式 `categories`。
"""

from .client import PipelineClient, PipelineError

__all__ = ["PipelineClient", "PipelineError"]
