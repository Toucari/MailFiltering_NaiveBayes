# 系统用户界面文档

## 界面架构
![界面结构图](interface_structure.dot)

## 核心模块

### 1. 控制面板 (dashboard.html)
```dot
include::mail_cleaning_flow.dot[]
```
- 采用Bootstrap 5响应式布局
- 集成实时性能监控图表(Chart.js)
- 训练参数配置表单支持：
  - TF-IDF/词袋模型切换
  - N-gram范围配置
  - 最大特征数调节

### 2. 登录认证 (login.html)
- 双因素认证机制
- IMAP/POP3协议支持
- 会话管理通过Redis实现

### 3. 邮件列表 (email_list.html)
```dot
include::system_service.dot[]
```
- 分页加载(每页50条)
- 实时刷新机制(5分钟/次)
- 支持附件标识显示

### 4. 邮件详情 (email_detail.html)
- MIME内容解析
- 原始邮件查看功能
- 分类修正提交接口

## 异常处理流程
![清洗流程](mail_cleaning_flow.dot)

## 技术特性
- AJAX异步交互
- JWT令牌认证
- 基于Flask-Session的会话管理
- MongoDB文档存储
