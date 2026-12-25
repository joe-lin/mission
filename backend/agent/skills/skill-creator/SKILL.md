---
name: skill-creator
icon: ◇
permissions: []
risk_level: low
approval_required: false
description: Guide for creating effective skills. This skill should be used when users want to create a new skill (or update an existing skill) that extends Claude's capabilities with specialized knowledge, workflows, or tool integrations.
---

# Skill Creator

This skill provides guidance for creating effective skills.

## About Skills

Skills are modular, self-contained packages that extend capabilities by providing specialized knowledge, workflows, and tools.

### What Skills Provide

1. Specialized workflows - Multi-step procedures for specific domains
2. Tool integrations - Instructions for working with specific file formats or APIs
3. Domain expertise - Company-specific knowledge, schemas, business logic
4. Bundled resources - Scripts, references, and assets for complex tasks

## Core Principles

### Concise is Key

The context window is a public good. Only add context the model doesn't already have.

### Anatomy of a Skill

```
skill-name/
├── SKILL.md (required)
│   ├── YAML frontmatter (name + description)
│   └── Markdown instructions
└── Bundled Resources (optional)
    ├── scripts/       - Executable code
    ├── references/    - Documentation for context
    └── assets/        - Files used in output
```

### Progressive Disclosure

1. **Metadata (name + description)** - Always in context
2. **SKILL.md body** - When skill triggers
3. **Bundled resources** - As needed

## Mission 平台约束（必读）

本系统里的 Skill 分两类，创建路径完全不同，务必区分：

- **内置 Skill（全局共享）**：由平台维护，位于 `backend/agent/skills/<name>/SKILL.md`，所有用户可见。
  不要在你的任务里创建或修改这里的目录，那会让所有用户都看到。
- **用户自建 Skill（按登录用户隔离）**：只属于当前用户，必须通过下面的 API 保存，
  不能写到任何共享文件系统目录。

用户自建 Skill 的保存方式：

- 新建/更新：`PUT /api/v1/agents/skills/custom`，JSON body：
  `{"name": "<name>", "description": "<一句话说明>", "body": "<SKILL.md 正文>", "enabled": true}`
- 列出：`GET /api/v1/agents/skills/custom`
- 删除：`DELETE /api/v1/agents/skills/custom/<name>`

字段约束：`name` 为小写字母/数字/`-`/`_`，2-64 字符；`body` 最长 20000 字符。
保存后该 Skill 只在本人的聊天里被注入，其他用户看不到。

## Skill Creation Process

1. Understand the skill with concrete examples
2. Plan reusable skill contents (instructions kept in the `body` field)
3. Compose the SKILL.md body (frontmatter 之外的指令正文)
4. Save it to the current user's space via `PUT /api/v1/agents/skills/custom`
5. Iterate based on real usage

`scripts/init_skill.py` 与 `scripts/package_skill.py` 只供平台维护内置 Skill 时使用，
不要用它们在 `backend/agent/skills/` 下创建用户自建 Skill。

## References

- `references/workflows.md` - Sequential workflows and conditional logic
- `references/output-patterns.md` - Template and example patterns
