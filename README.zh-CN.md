# multi-llm-wiki

**基于 Karpathy llm-wiki 模式的多领域、跨引用的 LLM 知识库框架。**

> [English Documentation](README.md)

不同于 RAG（每次查询重新检索原始文档），本模式让 LLM 将原始素材**编译**为持久化、交叉链接的 Markdown 知识库。在此基础上，增加了**多知识库互联层**，允许将大型知识域拆分为独立的 Wiki（如采购、工程建设、房地产管理），同时通过轻量级跨引用机制实现知识库间的互联互通。

---

## 与原 llm-wiki-skill 的区别

原 [llm-wiki-skill](https://github.com/lewislulu/llm-wiki-skill) 面向单主题 Wiki。**multi-llm-wiki** 在其基础上扩展了：

| 功能 | 原 llm-wiki | multi-llm-wiki |
|------|------------|----------------|
| 单 Wiki 构建 | ✅ | ✅ |
| 多 Wiki 互联 | ❌ | ✅ |
| 跨 Wiki 引用索引 (`cross-index.md`) | ❌ | ✅ |
| 跨 Wiki 链接检测脚本 (`cross-link.py`) | ❌ | ✅ |
| CLAUDE.md 跨 Wiki 路由表 | ❌ | ✅ |
| Lint 跨 Wiki 索引健康检查 (Pass 8) | ❌ | ✅ |

---

## 安装

```bash
# 复制到 agent 的 skills 目录
cp -r llm-wiki/ ~/.claude/skills/multi-llm-wiki/
# 或用于 Codex
cp -r llm-wiki/ ~/.codex/skills/multi-llm-wiki/
```

---

## 快速开始 — 单 Wiki

```bash
# 1. 创建一个新 Wiki
python3 llm-wiki/scripts/scaffold.py ~/my-wiki "我的研究主题"

# 2. 放入原始素材
cp my-article.md ~/my-wiki/raw/articles/

# 3. 告诉 LLM agent："ingest raw/articles/my-article.md"

# 4. 提问："wiki 中关于 X 的内容是什么？"

# 5. 定期运行 lint
python3 llm-wiki/scripts/lint_wiki.py ~/my-wiki
```

---

## 多 Wiki 体系搭建（核心功能）

当知识领域过大，单个 Wiki 的 CLAUDE.md 和 index 无法承载时，拆分为多个独立 Wiki 并通过跨引用机制联动。

### 目录结构

```
<项目根目录>/
├── caigou/                  ← 每个 Wiki 是完全独立的文件夹
│   ├── CLAUDE.md            ← Schema + 跨 Wiki 路由表
│   ├── wiki/
│   │   ├── index.md         ← 本 Wiki 导航
│   │   ├── concepts/        ← 概念页
│   │   ├── cross-index.md   ← 跨 Wiki 引用索引
│   │   └── ...
│   ├── raw/                 ← 原始素材（不可变）
│   ├── log/                 ← 操作日志
│   └── audit/               ← 人工反馈
├── gongcheng/               ← 另一个独立 Wiki
│   ├── CLAUDE.md
│   ├── wiki/cross-index.md
│   └── ...
└── ...
```

### 从零搭建完整流程

**第一步：创建项目目录并脚手架各 Wiki**

```bash
mkdir my-project

# 每个 scaffold 生成完整 Wiki，含 cross-index.md + CLAUDE 路由表模板
python3 llm-wiki/scripts/scaffold.py my-project/caigou "采购知识库"
python3 llm-wiki/scripts/scaffold.py my-project/gongcheng "工程建设知识库"
# 按需添加更多 Wiki...
```

**第二步：独立建设每个 Wiki 的内容**

逐个 Wiki 进行 ingest 和 compile。**此阶段不要做跨 Wiki 引用**，确保每个 Wiki 内部知识体系先完整。

```
# 在每个 Wiki 的工作目录中，对 LLM agent 说：
"ingest raw/articles/01-某文件.md"
"ingest raw/articles/02-某文件.md"
"compile — 整理概念页结构"
```

**第三步：在概念页中写入跨 Wiki 标注**

当 Wiki A 的某个概念页需要引用 Wiki B 的概念时，使用标准格式标注：

```markdown
> **跨 wiki**：工程建设类资质见 [[../gongcheng/wiki/concepts/施工单位资质|施工单位资质]]。
```

**第四步：运行 cross-link.py 检测跨 Wiki 关联**

```bash
# 扫描模式：展示所有 Wiki 中检测到的跨 Wiki 链接
python3 llm-wiki/scripts/cross-link.py my-project

# 示例输出：
# ── caigou/ ──
#   Concept pages:   1 cross-wiki link(s) detected
#                    ⚠ 1 NOT in cross-index.md
#     wiki/concepts/供应商管理.md → ../gongcheng/wiki/concepts/施工单位资质

# 建议模式：同时将检测到的链接写入 cross-index.md（状态：🟡 待确认）
python3 llm-wiki/scripts/cross-link.py my-project --suggest
```

`cross-link.py` 能检测到：
- 概念页中的显式跨 Wiki wikilink（`../<wiki>/wiki/concepts/...`）
- CLAUDE.md 路由表中指向其他 Wiki 的条目
- 交叉一致性：Wiki A 声称引用了 Wiki B 的某概念，但 Wiki B 的被动引用列表中未记录

**第五步：审查并确认 🟡 条目**

在每个 Wiki 中运行 `compile`。LLM 会将 `cross-index.md` 中所有 🟡 待确认条目展示给你：

```
# 在 caigou/ 目录中对 LLM agent 说：
"compile — 审查 cross-index.md 中的 🟡 待确认条目"
```

- 确认 → 改为 🟢 已确认，必要时更新 `CLAUDE.md` 路由表
- 拒绝 → 改为 🔴 已废弃 或删除该条目

**第六步：运行 lint 验证**

```bash
# 每个 Wiki 独立检查
python3 llm-wiki/scripts/lint_wiki.py my-project/caigou
python3 llm-wiki/scripts/lint_wiki.py my-project/gongcheng

# Pass 8 专门检查 cross-index.md 健康状态
#   - 格式是否正确
#   - 必填字段是否完整
#   - 是否有过期的 🟡 条目待处理
```

---

## 跨 Wiki 引用机制详解

### 三层引用文件

| 文件 | 用途 | 维护方式 |
|------|------|---------|
| `CLAUDE.md` 中的 `## 跨知识库引用` 路由表 | 查询时快速关键词→Wiki 路由 | 半自动（LLM compile 时提议，人工确认） |
| `wiki/cross-index.md` | 详细的概念→概念跨 Wiki 关系索引 | 半自动（ingest + cross-link.py 发现，compile 确认） |
| 概念页中的 `[[../wiki/...]]` 标注 | 概念页正文中的显式跨 Wiki 引用 | LLM 在 ingest/compile 时写入 |

### 半自动维护流程

```
┌──────────┬─────────────────────────────────────────────────────────┐
│ Ingest   │ LLM 读取 raw 文件 → 发现跨领域引用                       │
│          │ → 写入 🟡 条目到 cross-index.md                         │
│          │ → 不修改 CLAUDE.md 路由表                                │
├──────────┼─────────────────────────────────────────────────────────┤
│ Compile  │ LLM 列出所有 🟡 条目 → 人工确认/拒绝                     │
│          │ → 如有新的 🟢 条目，更新 CLAUDE.md 路由表                │
├──────────┼─────────────────────────────────────────────────────────┤
│ Query    │ LLM 读取 CLAUDE 路由表 + cross-index.md                  │
│          │ → 如需外部知识，输出跨 Wiki 提示                          │
├──────────┼─────────────────────────────────────────────────────────┤
│ Lint     │ Pass 8 验证 cross-index.md 格式 + 过期 🟡 条目          │
├──────────┼─────────────────────────────────────────────────────────┤
│cross-link│ 扫描所有 Wiki → 检测遗漏的跨引用 → 可自动写入 🟡 条目    │
└──────────┴─────────────────────────────────────────────────────────┘
```

### 跨 Wiki 查询行为

当在 Wiki A 中提问需要 Wiki B 的知识时：

1. LLM 读取 `CLAUDE.md` 路由表 → 关键词匹配
2. LLM 读取 `wiki/cross-index.md` → 确认详细关系
3. LLM 输出标准提示：`该信息位于 ../gongcheng/wiki/concepts/施工单位资质.md，请切换到对应知识库继续查询。`
4. **停止等待。** 不会编造其他 Wiki 的内容。

---

## 脚本说明

| 脚本 | 用途 | 用法 |
|------|------|------|
| `scaffold.py` | 创建新 Wiki 目录结构（含 cross-index.md 和 CLAUDE 路由表模板） | `python3 scaffold.py <路径> <标题>` |
| `lint_wiki.py` | 8 项健康检查（含 Pass 8 cross-index 验证） | `python3 lint_wiki.py <Wiki 路径>` |
| `cross-link.py` | 多 Wiki 跨域关联检测与索引构建 | `python3 cross-link.py <项目根目录> [--suggest]` |
| `audit_review.py` | 按目标文件分组展示待处理的人工反馈 | `python3 audit_review.py <Wiki 路径> --open` |

---

## 仓库结构

```
multi-llm-wiki/
├── llm-wiki/                    ← 核心 skill
│   ├── SKILL.md                 ← 主 skill 文件（LLM agent 读取）
│   ├── references/
│   │   ├── schema-guide.md      ← CLAUDE.md schema 模板指南
│   │   ├── article-guide.md     ← Wiki 文章写作规范
│   │   ├── log-guide.md         ← log/ 目录约定
│   │   ├── audit-guide.md       ← audit 文件格式与处理流程
│   │   └── tooling-tips.md      ← Obsidian、qmd、插件使用技巧
│   └── scripts/
│       ├── cross-link.py        ← 多 Wiki 跨域关联检测
│       ├── scaffold.py          ← 新 Wiki 脚手架
│       ├── lint_wiki.py         ← 8 项健康检查（含 cross-index）
│       └── audit_review.py      ← 人工反馈分组展示
├── audit-shared/                ← 共享 TypeScript 库
├── plugins/obsidian-audit/      ← Obsidian 反馈插件
└── web/                         ← 本地预览 + 反馈服务
```

---

## 使用场景

- **研究深读** — 数周内持续阅读某领域论文/文章，Wiki 随理解演进
- **多领域知识库** — 如物资采购体系：物资采购 + 工程建设 + 房地产管理
- **团队知识库** — 汇聚 Slack 讨论、会议记录、项目文档
- **阅读伴侣** — 每读完一本书的一章就 ingest，最终形成完整的读书 Wiki

---

## 故障排查

| 症状 | 排查要点 |
|------|---------|
| `cross-link.py` 找不到 Wiki | 每个 Wiki 目录必须有 `CLAUDE.md` + `wiki/cross-index.md` |
| LLM 未提示跨 Wiki 路由 | 检查 `CLAUDE.md` 是否有 `## 跨知识库引用` 章节 |
| 交叉一致性报错 | Wiki A 引用了 Wiki B 的概念，但 B 的 cross-index 未记录 |
| 🟡 条目堆积过多 | 运行 `compile` 并审查——过期条目会膨胀索引 |

---

## 致谢

本项目基于 **[llm-wiki-skill](https://github.com/lewislulu/llm-wiki-skill)** 派生扩展，原作者为 [Lewis Liu (lylewis@outlook.com)](https://github.com/lewislulu)，灵感来源于 [Andrej Karpathy 的 llm-wiki Gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)。

multi-llm-wiki 在原项目基础上新增的核心功能：
- 多 Wiki 互联机制（`cross-index.md` + `cross-link.py`）
- CLAUDE.md 跨 Wiki 路由表
- Lint Pass 8 跨 Wiki 索引健康检查
- 完整的中文文档支持

---

## 相关项目

- [Karpathy's original Gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
- [llm-wiki-skill](https://github.com/lewislulu/llm-wiki-skill) — 原始单 Wiki skill
- [pedronauck/skills karpathy-kb](https://github.com/pedronauck/skills/tree/main/skills/karpathy-kb)
- [qmd](https://github.com/tobi/qmd) — Markdown Wiki 语义搜索

---

## 许可证

MIT
