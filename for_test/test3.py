import matplotlib.pyplot as plt
import numpy as np

# 数据准备
metrics = ['准确率', '精确率', '召回率', 'F1值']
values = [0.9653, 0.9705, 0.9773, 0.9739]

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号

# 创建图形和轴对象
fig, ax = plt.subplots(figsize=(10, 6))

# 创建柱状图
bars = ax.bar(metrics, values,
              color=['#3498db', '#e74c3c', '#2ecc71', '#9b59b6'],  # 设置不同的颜色
              width=0.6,  # 设置柱子宽度
              alpha=0.8)  # 设置透明度

# 添加标题和标签
ax.set_title('模型性能评估指标', fontsize=14, pad=20)
ax.set_ylabel('得分', fontsize=12)

# 设置y轴范围和网格
ax.set_ylim(0, 1)
ax.grid(True, axis='y', linestyle='--', alpha=0.7)

# 在柱子上方添加数值标签
for bar in bars:
    height = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2., height,
            f'{height:.2%}',  # 格式化为百分比
            ha='center', va='bottom',
            fontsize=11)

# 调整布局
plt.tight_layout()

# 显示图形
plt.show()