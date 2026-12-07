# annual-software-roundup

> 把你 Mac 上装了什么，做成一份能发出去的年度盘点页面。

扫描 `/Applications` → 提取图标和元数据 → 生成一个**单文件网页**。

```
python3 src/collect.py                            # 扫描本机 → data/apps.json + icons/
python3 src/build.py --markdown outputs/apps.md   # 渲染 → outputs/index.html
```

打开 `outputs/index.html` 就是成品。整个 `outputs/` 传到任何静态托管（GitHub Pages、Vercel、对象存储）都能直接用。

**依赖：** Python 3.10+、macOS 自带工具（`mdls` / `sips` / `du`）。不需要 `pip install`。

---

## 长什么样

七屏滚动，深色/浅色自动跟随系统，手机上看也不会垮：

| | 内容 |
|---|---|
| 1 | **封面** — 一个大数字：装了多少个、占多少 GB |
| 2 | **结论** — 这一个月真正打开过几个 |
| 3 | **图标墙** — 全部图标铺开，按打开次数排序，常用的亮、沉睡的灰 |
| 4 | **体积榜** — 前十名吃掉多少硬盘 |
| 5 | **分类** — 分进十个抽屉，各多少个、多大 |
| 6 | **观察** — 你自己写的话（可选，支持统计变量） |
| 7 | **全量清单** — 默认折叠的附录，不占版面 |

想先看效果？用附带的虚构数据跑一遍：

```bash
python3 src/build.py --data examples/sample-apps.json \
                     --config config.example.json \
                     -o /tmp/demo.html
```

---

## 为什么这么做

第一版是「长文 + 完整表格」，15 屏，前 2 屏之后没人看。

现在的取舍：

- **清单从正文移到附录，默认折叠。** 想看的人点开，不想看的人不被它挡住。
- **图标墙是唯一的视觉重点。** 120 个图标一次铺出来，比任何表格都直接。「亮 vs 灰」不用解释就懂。
- **顺序是 画面 → 结论 → 细节。** 先给冲击，再给数据，最后才给清单。
- **一屏一个主题。** 每屏 `min-height:100vh`，滚动自带节奏。

更多设计取舍记在 [docs/DESIGN.md](docs/DESIGN.md)。

---

## 配置

```bash
cp config.example.json config.json
```

`config.json` 已在 `.gitignore` 里，不会被提交。

```jsonc
{
  "title": "我的 2026 年度软件盘点",
  "author": "你的名字",
  "year": 2026,

  // 图标墙排序：frequency（打开次数，默认）/ recency（最近使用）/ size（体积）
  "mosaic_sort": "frequency",

  // 显示名：key 是采集到的原始名，value 是展示名
  "display_names": { "someapp": "Some App" },

  // 分类：手动指定优先于自动猜测。不写也能跑，会按 bundle id 猜
  "categories": {
    "AI 助手 & Agent": ["App A", "App B"],
    "终端 & Shell": ["Terminal", "Kitty"]
  },

  // 每个应用的一句话描述
  "descriptions": { "App A": "一句话说明它是干什么的。" },

  // 观察段落
  "notes": [{ "title": "标题", "body": "<p>正文</p>" }]
}
```

### 文案变量

`notes[].title` 和 `notes[].body` 里可以写变量，数据变了自动更新：

| 变量 | 含义 |
|---|---|
| `{total}` / `{total_gb}` | 应用总数 / 总占用 |
| `{alive}` / `{dormant}` | 最近一个月用过 / 沉睡的个数 |
| `{alive_gb}` / `{dormant_gb}` | 对应体积 |
| `{top10_gb}` / `{top10_pct}` | 体积前十的合计与占比 |
| `{biggest_cat}` | 最大的分类名 |
| `{biggest_cat_n}` / `{biggest_cat_gb}` | 最大分类的个数与体积 |
| `{terminal_n}` | 「终端 & Shell」分类的个数 |

---

## 数据怎么来的

| 字段 | 来源 |
|---|---|
| 显示名 | `CFBundleDisplayName` → `CFBundleName` → 目录名 |
| 版本 | `CFBundleShortVersionString` |
| 体积 | `du -sm` |
| 最后使用 | Spotlight 的 `kMDItemLastUsedDate` |
| 打开次数 | Spotlight 的 `kMDItemUseCount` |
| 安装时间 | `kMDItemDateAdded` |
| App Store 来源 | 是否存在 `Contents/_MASReceipt` |
| 图标 | `sips` 从 `.icns` 转 256px PNG |

### 踩过的坑

代码里都处理了，但值得知道：

- **系统应用是符号链接。** `/Applications/Safari.app` 指向 Cryptexes，`du` 会得到 0。用真实路径。
- **iOS 移植应用的图标是 CgBI 变体 PNG。** 苹果私有格式，浏览器解码不了。必须用 `sips` 重新编码。
- **iOS 应用的 `Info.plist` 在 `.app/Wrapper/<Xxx>.app/Info.plist`**，注意 `Wrapper` 在 `.app` 下，不在 `Contents` 下。
- **空壳目录**（没有 `Info.plist`）直接跳过。

---

## 这两个字段都不完全可靠

**`kMDItemLastUsedDate`** 只记录通过 LaunchServices 启动的应用。命令行工具、后台常驻、URL scheme 拉起的都不留痕。所以「数据为空」不代表没用过——页面上写的是「沉睡」，不是「没用过」。

**`kMDItemUseCount` 是累计值。** 一个上周才装但天天用的应用，累计次数可能不如一个装了两年每周开一次的老应用。所以它反映的是「历史总次数」，不是「最近的使用强度」。

覆盖率也不是 100%——在作者机器上 119 个应用里有 108 个有这个字段，其余排序时排到末尾。

---

## 隐私

这个工具会生成一份「你装了哪些软件」的清单，这份清单能推断出职业、技术栈、作息。

**代码和你的数据是分开的。** `.gitignore` 已经把个人数据排除：

```gitignore
outputs/
data/apps.json
config.json
```

整个流程没有任何网络请求，断网可跑。

详细说明见 [docs/PRIVACY.md](docs/PRIVACY.md)。

---

## 换个方向用

`build.py` 只依赖 `apps.json` 的字段结构，不关心数据从哪来。喂一个同样结构的 JSON 就能做别的盘点：

- iPhone 上装了多少 App
- 书架上多少本书
- Steam 库里多少游戏买了没玩

---

## 文件结构

```
├── src/
│   ├── collect.py          扫描 /Applications → data/apps.json
│   └── build.py            渲染 → index.html（+ 可选 markdown）
├── examples/
│   └── sample-apps.json    虚构数据，用来试跑
├── docs/
│   ├── DESIGN.md           设计取舍与试错记录
│   └── PRIVACY.md          隐私说明与提交前自查
├── config.example.json     配置模板
├── config.json             你的配置（不提交）
├── data/apps.json          采集结果（不提交）
└── outputs/                生成的页面和图标（不提交）
```

`collect.py` 和 `build.py` 之间只靠 `apps.json` 通信，可以单独替换其中任何一个。

---

## License

[MIT](LICENSE)

提取出的应用图标属各自版权方，不随本项目分发。
