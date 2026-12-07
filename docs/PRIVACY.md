# 隐私说明

这个工具做的事情，本质上是**把你电脑上装了哪些软件整理成一份清单**。这件事有两个层面的隐私风险，用之前应该知道。

---

## 一、数据会离开你的电脑吗

**不会。** 整个流程没有任何网络请求：

```
collect.py  →  读本地 /Applications、调 mdls/sips/du  →  data/apps.json
build.py    →  读 apps.json + 本地图标              →  outputs/index.html
```

唯一的网络行为是你在 `index.html` 里点开某个链接——但生成的文件本身不含任何外部请求（字体用系统字体，图标是本地文件，没有 CDN、没有统计脚本）。

你可以断网跑一遍验证。

---

## 二、生成的内容里有什么

| 内容 | 敏感度 | 说明 |
|---|---|---|
| 应用名称、版本号 | 中 | 能推断出你的职业、技术栈、生活习惯 |
| 安装体积、最后使用时间 | 中 | 能推断出你的工作节奏 |
| **打开次数** | **高** | 能推断出你每天在用哪个工具，甚至作息 |
| 应用图标 | 低 | 第三方版权素材，见下 |

### 为什么「装了哪些软件」算隐私

一份应用清单能暴露的东西比想象中多：

- 装了三个不同的 IDE → 可能是个全栈开发
- 装了某几个协同办公套件 → 大概能猜出在什么样的公司
- 装了两个密码管理器 → 对安全有点要求
- 装了某个小众网络工具 → 能推断出网络环境
- 打开次数里某个 IM 是第二名的三倍 → 这个人一天有多少时间在聊天软件上

单独看每一条都不算什么，凑在一起就是一份相当精确的画像。

---

## 三、开源时怎么处理

本项目采用**代码与数据分离**的结构：

```
仓库里有的：         仓库里没有的：
├── src/             ├── config.json      ← 你的分类、描述、观察
├── config.example.json   ├── data/apps.json   ← 你装了哪些软件
├── examples/        └── outputs/          ← 生成的页面和图标
├── docs/
└── LICENSE
```

`.gitignore` 已经把个人数据排除：

```gitignore
outputs/
data/apps.json
config.json
```

**这三行是这个项目最重要的部分。** 删掉它们，你的软件清单就跟着 commit 进公开仓库了。

### 提交前自查

```bash
# 应该只看到 src/、docs/、examples/、配置文件模板
git status

# 确认没有个人数据被跟踪（应该没有输出）
git ls-files | grep -E "^(config\.json|data/apps\.json|outputs/)"

# 全局扫一遍敏感词
grep -riE "你的用户名|/Users/[a-z]+|token|secret|password" \
  --include="*.py" --include="*.md" --include="*.json" .
```

如果 `git ls-files` 那条命令有输出，说明已经提交过了，用
`git rm --cached <file>` 移除并重新 commit（历史里仍然有，需要 `git filter-repo` 才能彻底清掉）。

---

## 四、图标版权

`collect.py` 会从每个 `.app` 里提取图标。这些图标是**第三方版权素材**，不属于本项目。

- 自己本地用：没问题
- 把生成的页面发出去（博客、社交平台）：属于合理引用，通常没问题
- **把图标文件提交进开源仓库：不建议**

所以 `outputs/` 整个目录都被 `.gitignore` 排除了。

---

## 五、如果不想暴露真实数据

`build.py` 只依赖 `apps.json` 的字段结构。想分享效果但不想暴露清单，可以：

1. 用 `examples/sample-apps.json` 这份虚构数据跑
2. 或者手改 `apps.json` 里的应用名再渲染

```bash
python3 src/build.py \
  --data examples/sample-apps.json \
  --config config.example.json \
  -o /tmp/demo.html
```

---

## 六、这个工具不做什么

- 不读取任何应用的内容、配置、登录状态
- 不读取浏览记录、文件、消息
- 不上传任何数据
- 不需要任何权限（除了读 `/Applications`，这是普通用户就能做的）

它调用的三个系统命令：`mdls`（读文件元数据）、`sips`（图片转码）、`du`（算体积）。
