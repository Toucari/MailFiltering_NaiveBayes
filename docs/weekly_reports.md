# 基于朴素贝叶斯的垃圾邮件过滤系统开发周志

## 中期检查阶段（2025.1.1-2025.3.30）

### 2025-02-28
**模型调优工作**  
在machine_learning.py中增加网格搜索参数配置，优化朴素贝叶斯模型的平滑参数alpha值。通过交叉验证发现当alpha=0.5时，模型在测试集上的F1-score提升至0.92。

**教师意见**：建议在dashboard.html中增加混淆矩阵可视化模块，便于观察各类邮件的误判情况。

**修改方案**：
1. 在dashboard.js中补充ECharts图表渲染逻辑
2. 新增模型评估路由/api/evaluation（app.py第134-158行）
3. 使用Flask-Session扩展缓存评估结果（config.py新增Redis配置）

## 完善论文阶段（2025.3.30-2025.4.25）

### 2025-04-10
**系统测试用例设计**  
在test_mail_connection.py中新增以下测试场景：
1. 异常登录测试（包含空密码、错误协议类型等9种边界情况）
2. 大附件下载性能测试（模拟50MB附件下载，优化data_process.py的流式处理逻辑）

**教师意见**：建议补充邮件分类修正功能的历史记录追踪。

**修改方案**：
1. 在email_detail.html增加操作日志面板（第88-105行）
2. MongoDB中新增classification_log集合（mongodb_structure.dot更新schema）

## 答辩准备阶段（2025.4.26）

**压力测试结果**  
使用JMeter对/api/classify接口进行负载测试（HTTP Request.jmx）：
- 100并发下平均响应时间≤300ms
- 错误率稳定在0.05%以下

**代码优化**：
1. 在app.py中增加请求队列管理（第227-245行）
2. Redis缓存层新增邮件预处理结果缓存（配置TTL=600s）