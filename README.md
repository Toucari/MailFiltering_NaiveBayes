## MailFiltering_NaiveBayes

**基于朴素贝叶斯的智能邮件分类系统**，支持中英文混合垃圾邮件识别，提供 Web 可视化管理面板与命令行训练两种使用方式。核心机器学习模块（向量化器、特征选择器、分类器）均为**纯手写实现**，不依赖 sklearn 等高级 ML 库。

------

### 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [使用方法](#使用方法)
- [项目结构](#项目结构)
- [技术细节](#技术细节)
- [性能指标](#性能指标)
- [注意事项](#注意事项)
- [数据集](#数据集)
- [许可](#许可)

------

### 功能特性

| 模块             | 功能说明                                                     |
| ---------------- | ------------------------------------------------------------ |
| **邮件收发**     | 支持 IMAP / POP3 协议收取邮件，SMTP 协议发送邮件             |
| **智能分类**     | 基于朴素贝叶斯模型自动识别垃圾邮件与正常邮件                 |
| **Web 管理面板** | 邮件列表浏览、分类筛选、详情查看、分页展示、图表统计         |
| **模型训练**     | 命令行或 Web 端可视化训练，支持多种特征提取与分类器配置      |
| **多种分类器**   | 标准朴素贝叶斯 / 快速朴素贝叶斯 / 投票集成分类器             |
| **多种特征提取** | TF-IDF + N-gram / 词袋模型（Bag of Words）                   |
| **自动巡检**     | 后台定时扫描收件箱新邮件并自动归类                           |
| **模型评估**     | 输出准确率（Accuracy）、精确率（Precision）、召回率（Recall）、F1 值 |
| **用户认证**     | 注册 / 登录 / Session 会话管理，支持多用户                   |
| **草稿管理**     | 支持保存邮件草稿                                             |

------

### 技术栈

| 层面         | 技术                                                         |
| ------------ | ------------------------------------------------------------ |
| **后端框架** | Flask                                                        |
| **数据库**   | MongoDB (PyMongo)                                            |
| **密码加密** | Flask-Bcrypt                                                 |
| **前端**     | Bootstrap 5, Chart.js, Jinja2                                |
| **分词**     | jieba（中文）、NLTK（英文）                                  |
| **数据科学** | NumPy, SciPy, Pandas                                         |
| **定时任务** | APScheduler                                                  |
| **手写 ML**  | TF-IDF 向量化器、词袋向量化器、卡方检验特征选择器、朴素贝叶斯分类器 |

------

### 环境要求

- **Python 3.9+**
- **MongoDB**（默认连接 `mongodb://localhost:27017`）
- **QQ 邮箱账号**及 SMTP / IMAP 授权码（或其他支持 IMAP/POP3/SMTP 的邮箱）

------

### 快速开始

#### 1. 克隆项目

```bash
git clone <this-repo-url>
cd MailFiltering_NavieBayes
```

#### 2. 创建虚拟环境并安装依赖

```bash
python -m venv venv

# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

若项目根目录暂无 `requirements.txt`，可手动安装以下核心依赖：

```bash
pip install flask flask-bcrypt pymongo jieba nltk numpy scipy pandas \
            openpyxl beautifulsoup4 lxml urlextract tqdm python-dotenv apscheduler
```

#### 3. 配置 MongoDB

确保本地 MongoDB 服务已启动。项目默认连接数据库 `mail_filter`：

```
mongodb://localhost:27017/mail_filter
```

#### 4. 添加邮箱账号

编辑 `add_qqmail.py`，将邮箱地址和授权码替换为你的信息后执行：

```bash
python add_qqmail.py
```

如需重置用户信息，可运行：

```bash
python recreate_user.py
```

> **获取 QQ 邮箱授权码**：登录 [QQ 邮箱网页版](https://mail.qq.com) → 设置 → 账户 → POP3/SMTP 服务 → **开启**并**生成授权码**。

#### 5. 准备数据集

项目默认使用 **TREC06 公开数据集**，将数据集放在 `DataSet/` 目录下：

```
DataSet/
├── trec06c/              # 中文邮件数据集
│   └── ...
├── trec06p/              # 英文邮件数据集
│   └── ...
├── trec06c.tar           # 原始压缩包
└── trec06p.tar           # 原始压缩包
```

首次运行时，系统会自动加载并清洗数据集，生成 `Data/train.xlsx` 和 `Data/test.xlsx`。

------

### 使用方法

#### 方式一：Web 界面（推荐）

```bash
python app.py
```

浏览器访问 **http://localhost:5000**，进入登录页面。

| 功能         | 说明                                                         |
| ------------ | ------------------------------------------------------------ |
| **控制面板** | 邮件总量统计、垃圾/正常邮件分布图、最新邮件动态              |
| **邮件列表** | 浏览邮箱中的邮件，支持按正常/垃圾邮件分类筛选、分页查看      |
| **邮件详情** | 查看邮件正文及分类结果                                       |
| **写邮件**   | 通过 SMTP 发送邮件                                           |
| **草稿箱**   | 管理已保存的邮件草稿                                         |
| **训练模型** | 选择特征提取方式（TF-IDF / 词袋）、分类器类型与参数，点击训练 |
| **自动分类** | 系统后台每 5 分钟自动扫描未读邮件并分类                      |

#### 方式二：命令行训练

```bash
python main.py
```

执行流程：

1. 加载并分层抽样清洗训练数据
2. 提取特征词（默认 TF-IDF + N-gram）
3. 训练朴素贝叶斯模型
4. 在测试集上评估并输出各项指标

#### 方式三：TREC06 数据集专用训练

```bash
python mi_trec06.py
```

使用 TREC06 数据集进行训练与评估，支持中英文混合分词、分层抽样。

------

### 项目结构

```
MailFiltering_NavieBayes/
│
├── 📄 应用入口
│   ├── app.py                 # Flask Web 应用（路由/认证/API）
│   ├── main.py                # 命令行训练入口
│   └── config.py              # 配置文件
│
├── 🧠 机器学习核心
│   ├── machine_learning.py    # 手写分类器、向量化器、特征选择器、评估指标
│   ├── train_model.py         # 数据预处理 + 特征提取 + 模型训练管线
│   ├── mail_identification.py # 模型加载、预测、分类逻辑
│   └── data_process.py        # 数据清洗（HTML解析/分词/URL提取/分层抽样）
│
├── 📧 邮件客户端
│   ├── mail_client.py         # IMAP/POP3收取 & SMTP发送
│   └── mail_client_backup.py  # 备份版本
│
├── 📊 数据集处理
│   ├── load_trec06_dataset.py # TREC06 数据集加载（多进程+缓存）
│   └── mi_trec06.py           # TREC06 训练评估入口
│
├── ⚙️ 工具脚本
│   ├── add_qqmail.py          # 添加邮箱账号
│   ├── recreate_user.py       # 重置用户
│   └── tasks.py               # 定时任务（自动收取邮件）
│
├── 📦 数据与模型
│   ├── Model/                 # 训练好的模型（.pkl）
│   ├── Data/                  # 训练/测试数据（.xlsx, .npz）
│   └── DataSet/               # TREC06 原始数据集
│
├── 🌐 Web 资源
│   ├── templates/             # Jinja2 模板（登录/控制面板/邮件列表/写邮件/草稿箱）
│   ├── static/                # CSS/JS 静态资源
│   ├── uploads/               # 上传文件暂存
│   └── flask_session/         # Session 存储
│
├── 📋 辅助目录
│   ├── docs/                  # 文档
│   ├── drawio/ & drawio_output/  # 架构图
│   ├── jmeter_test/           # JMeter 性能测试
│   ├── test_reports/          # 测试报告
│   └── for_test/              # 测试文件
│
├── 📝 停用词表
│   ├── stopwords.txt          # 中文停用词
│   ├── stopwords_en.txt       # 英文停用词
│   └── stop-word/             # 补充停用词表
│
├── stopwords_en.txt
├── cookies.txt                # 调试用 cookie
├── *.log                      # 运行日志
└── README.md
```

------

### 技术细节

#### 分类器对比

| 分类器                         | 说明                                         | 适用场景       |
| ------------------------------ | -------------------------------------------- | -------------- |
| **标准朴素贝叶斯** (`nb`)      | 拉普拉斯平滑，特征概率独立计算               | 通用场景       |
| **快速朴素贝叶斯** (`fast_nb`) | 矩阵运算优化，训练与预测速度更快             | 大规模数据     |
| **投票集成分类器** (`voting`)  | 集成多个不同参数的贝叶斯分类器，多数投票决策 | 追求更高准确率 |

#### 特征提取

- **TF-IDF + N-gram**：词频-逆文档频率，支持 1~3 元 N-gram，可捕捉短语级特征
- **词袋模型（BoW）**：统计词语出现次数，简单高效

#### 特征选择

- **卡方检验（Chi-Square）**：筛选与类别标签关联度最高的特征词，降低维度、提升效率

#### 数据预处理管线

1. 邮件正文提取（跳过邮件头部）
2. HTML 标签解析（BeautifulSoup）
3. URL 提取与保留标记
4. 中英文混合分词（jieba + NLTK word_tokenize）
5. 停用词过滤（中英文双表）
6. 分层随机抽样（按语言 × 类别四维分层）

------

### 性能指标

训练完成后，系统输出类似以下评估结果：

```
===== 开始模型评估 =====
准确率 (Accuracy):   0.9754
精确率 (Precision):  0.9712
召回率 (Recall):     0.9823
F1值:                0.9767
```

> 实际指标取决于训练数据规模、特征提取参数及分类器配置。

------

### 注意事项

1. **授权码安全**：请勿将邮箱授权码提交到公开仓库，建议使用 `.env` 文件或环境变量管理
2. **首次训练**：启动 Web 服务时若检测到没有已训练模型，会自动执行首次训练
3. **MongoDB**：确保 MongoDB 服务已在 `localhost:27017` 运行，否则应用无法启动
4. **端口冲突**：若 5000 端口被占用，可在 `app.py` 末尾修改 `port` 参数
5. **数据集均衡**：训练样本应包含足够的垃圾邮件与正常邮件，以保证分类效果
6. **中英文停用词**：项目已内置中英文停用词表（`stopwords.txt` / `stopwords_en.txt`）

------

### 数据集

- **TREC06 中文数据集**（trec06c）：https://plg.uwaterloo.ca/~gvcormac/treccorpus06/
- **TREC06 英文数据集**（trec06p）：同上
- **阿里云天池中文垃圾邮件数据集**：https://tianchi.aliyun.com/dataset/207249

------

### 许可

本项目仅供 **学习研究** 使用。