# 参与与反馈

FinAgent-Lite 以现有竞赛代码为主干。新增检索、规则或预处理能力通过适配层接入，并补充可离线执行的最小回归测试。

问题报告请提供合成文档、查询、预期结果和实际轨迹，不发送 API Key、未脱敏日志或无权分发的数据。规则修改应说明适用条件和可能误伤的情况；性能收益应有同预算对照记录。

运行 python -m unittest discover -s tests -v；提交前运行 python scripts/audit_public_release.py。真实 MinerU 解析与模型调用的验证范围需写清，不将 mock 或合成样例结果当作真实题库准确率。
