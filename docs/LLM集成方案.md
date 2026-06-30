# LLM 集成方案

## 一、当前架构 vs 加LLM后的架构

### 当前（纯正则）
```
用户输入 → 正则解析器 → SQL生成器 → 执行 → 格式化输出
              ↑ 瓶颈：模糊查询理解力差
```

### 加LLM后
```
用户输入 → LLM语义理解 → SQL生成器 → 执行 → LLM结果解读 → 输出
              ↑ 替换正则          ↑ 新增自然语言总结
```

---

## 二、两个最佳插入点

### 插入点1: LLM 语义解析器（核心，解决当前最大痛点）

**位置**: `semantic/parser.py` → 新增 `LLMSemanticParser`

**做什么**: 把用户的自然语言问题直接转成结构化的 `SemanticContext`

```
用户: "查一下上个月O2O费用排名前十的门店"

LLM输出:
{
  "intent": "top_n",
  "metrics": ["o2o_fee"],
  "dimensions": ["orgname"],
  "time_range": "last_month",
  "sort_by": "desc",
  "limit": 10
}
```

**为什么加这里**: 
- 当前正则对模糊查询（"给我看看费用情况"、"哪个店成本最高"）匹配率低
- LLM天然理解同义词、上下文、隐含意图
- 输出结构化JSON，下游SQL生成器无需改动

### 插入点2: LLM 结果解读（锦上添花）

**位置**: `main.py` 的 `chat()` 函数中，查询结果返回后

**做什么**: 对查询结果生成自然语言总结和业务建议

```
数据: O2O费用1-5月趋势 [1月:276万, 2月:194万, 3月:177万, 4月:226万, 5月:245万]

LLM输出:
"📊 O2O费用在2-3月出现明显下降（降幅约36%），4-5月逐步回升。
 值得注意的是，1月O2O费用最高达276万，占总费用11%。
 💡 建议关注2-3月O2O费用下降原因，以及1月是否存在异常峰值。"
```

---

## 三、具体实现方案

### 文件结构

```
semantic/
├── llm_parser.py      # 新增: LLM语义解析器
├── parser.py           # 保留: 正则解析器作为fallback
├── engine.py           # 修改: 优先LLM, 降级正则
└── ...

utils/
├── llm_client.py       # 新增: LLM调用客户端
```

### LLM调用方式

在这个 CodeBuddy 环境中，可以直接利用 Agent 自身的 AI 能力，不需要外部API Key。通过 `subagent` 或直接在代码中构造 prompt 让当前 Agent 理解。

但更稳定的方案是：**在 chat() 函数中，把用户输入 + 可用的指标/维度列表一起发给 LLM，让它返回结构化JSON**。

伪代码：
```python
def llm_parse(query, metrics, dimensions):
    prompt = f"""你是桂中大药房数据分析助手。将用户问题转为JSON。

可用指标: {json.dumps(metrics)}
可用维度: {json.dumps(dimensions)}

用户问题: {query}

返回JSON: {{"intent":"", "metrics":[], "dimensions":[], "time_range":"", "sort_by":"", "limit":null}}
只返回JSON，不要解释。"""

    response = call_llm(prompt)  # 调用CodeBuddy的AI能力
    return json.loads(response)
```

### 降级策略

```
LLM解析 → 成功? → 直接用
              ↓ 失败
         正则解析 → 兜底
```

---

## 四、优先级建议

| 优先级 | 插入点 | 效果 | 复杂度 |
|:--:|------|------|:--:|
| 🔴 P0 | LLM语义解析 | 解决查询理解不准的核心问题 | 中 |
| 🟡 P1 | LLM结果解读 | 让回答更智能，带分析和建议 | 低 |

---

## 五、风险控制

1. **LLM可能生成错误SQL** → 保留Harness防火墙拦截
2. **LLM可能返回非JSON** → 加格式校验，失败降级正则
3. **延迟增加** → LLM调用约1-3秒，可加"思考中"提示
4. **成本** → 用CodeBuddy内置AI能力，零额外成本
