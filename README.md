# Redmi Watch 5 (标准版) — Apple Watch 加州圆形表盘 1:1 高精复刻

![Cover Banner](release_bandbbs/02_cover_banner_1600x900.png)

专门为 **Redmi Watch 5 标准版（`432×514` / `xmrw5` / `DeviceType="465"`）** 按 Apple Watch 官方无畸变正视图逐像素测绘打造的 **加州（California）圆形白色表盘** 原生表盘包与开源构建脚本。

- **米坛社区（BandBBS）发布页**：https://www.bandbbs.cn/resources/9654/
- **直接下载（v1.0，与米坛论坛上传版本完全一致）**：
  - 撑满大盘单包（主推，适合 AstroBox 一键安装）：[`release_bandbbs/AppleCalifornia_RW5_Large_v1.0.bin`](release_bandbbs/AppleCalifornia_RW5_Large_v1.0.bin)
  - 全版本四合一压缩包（含大盘 / 标准 / 兼容版）：[`release_bandbbs/AppleCalifornia_RW5_AllInOne_v1.0.zip`](release_bandbbs/AppleCalifornia_RW5_AllInOne_v1.0.zip)

---

## 核心亮点

- **官方细节 1:1 还原**：
  - 纯净陶瓷白表盘（`#F2F2F2`）+ 60 格饱满圆头胶囊刻度（12 格深灰小时条长于 48 格浅灰分钟条，外端严密齐平）
  - 1–12 数字采用 `SF-Compact-Display-Bold` 并严格按 watchOS 官方实测椭圆坐标定位
  - 还原经典纯黑细颈杆 + 纯黑粗描边白心胶囊指针 + 三层（黑外环 / 鲜红环 / 银白针心）表轴
  - 左下角三日历采用与表盘同心的**真·扇形圆角弧块**（当日单色银高亮）+ 粗体弧形中文星期
- **30fps 丝滑扫秒**：启用原生 `AnalogHands_smooth[33]`（33ms 刷新）+ 连续线性时/分针
- **四角动态数据 + 点击直达跳转**：
  - **顶部居中**：锁屏状态蓝色小锁（跟随系统锁屏 `3041`）
  - **左上角**：弧形电量条 + 弧形百分比（`0%–100%`）→ **点击直达「设置」**
  - **右上角**：弧形温度条 + 最低/最高温 + 实时温度（原生支持零下 `-19°C` 等负温显示）→ **点击直达「天气」**
  - **左下角**：弧形三日胶囊 + 弧形中文星期（`周日–周六`）→ **点击直达「日历」**
  - **右下角**：内层弧形「健身记录」+ 外层单色银三同心环（热量 / 步数 / 站立）→ **点击直达「今日活动」**
- **纯黑 OLED AOD 息屏**：独立低亮暗灰表盘环、12 小时刻度、1–12 数字与空心时/分针

![Features & Dual Size](release_bandbbs/03_preview_features_1600x900.png)

---

## 双尺寸版本说明（ID 独立，可同时安装不覆盖）

| 文件名 | 定位 | 白盘直径 / 左右边距 | 表盘 ID | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| `AppleCalifornia_RW5_Large_v1.0.bin` | **撑满大盘版（主推）** | `386px` / `23px` | `979850127` | 充分利用红米窄边框（相对 S9 45mm 放大 `1.16×`），右上温度贴弧倾斜 |
| `AppleCalifornia_RW5_Large_SafeCompat_v1.0.bin` | 大盘兼容备用版 | `386px` / `23px` | `979850128` | 仅右上温度改为水平显示，其余完全一致 |
| `AppleCalifornia_RW5_Std_v1.0.bin` | **苹果 1:1 原比例版** | `364px` / `34px` | `979850125` | 严格保留官方 `84%` 占屏留白感（相对 S9 45mm 放大 `1.09×`） |
| `AppleCalifornia_RW5_Std_SafeCompat_v1.0.bin` | 原比例兼容备用版 | `364px` / `34px` | `979850126` | 仅右上温度改为水平显示，其余完全一致 |

> **兼容提示**：极少数固件版本若出现右上角倾斜温度（`_angle`）位置偏移或不显示，直接刷入对应的 `SafeCompat` 版本即可解决。

---

## 安装方法

1. 从本仓库 [`release_bandbbs/`](release_bandbbs/) 或 [Releases](https://github.com/Solost475/rw5-apple-california/releases) 下载 `.bin` 文件（如为 `.zip` 合集请先解压）；
2. 打开 **[AstroBox](https://astrobox.online/)**（桌面端 / 移动端）连接 **Redmi Watch 5 标准版**；
3. 选择「安装本地表盘」，导入 `.bin` 文件一键同步即可。

---

## 从源码自行构建（Windows + Python 3.10+）

仓库不提交第三方编译器与外部字体，运行以下命令自动拉取编译工具链并重新生成全套 `.bin` 与宣传图：

```powershell
pip install pillow
python scripts/fetch_assets.py          # 拉取 EasyFace Gen2 Compiler v4.51 与所需构建依赖
python scripts/build_watchface.py       # 编译标准原比例版 (R=182, D=364px)
python scripts/build_watchface_large.py # 编译撑满大盘版 (R=193, D=386px)
python scripts/build_release_kit.py     # 生成社区封面图、功能图与 v1.0 发布包
```

---

## 声明与注意事项

- **仅适配 Redmi Watch 5 标准版（`432×514`）**，暂未在 eSIM 版或其他机型上测试，请勿跨机型强刷。
- 右上角温度进度条因固件对负值索引限制，零下默认锁定低温底弧、零上 `5°C–45°C` 正常动态滑动；实时数字本身完整支持零下负号。
- 本项目为个人学习交流与爱好复刻作品，**完全免费分享，禁止倒卖及商业用途**。
