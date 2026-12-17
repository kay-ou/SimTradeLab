# PTrade 原文对照与验证

原始来源为 [ptradeAPI 的原文档案](https://github.com/kay-ou/ptradeAPI/tree/main/docs/original)。
LAB 在 `tests/fixtures/ptrade_version_documents.json` 固定主文档版本、SHA-256、API 签名、使用场景、原文行号和财务文档来源，
通过 `tests/ptrade_version_contracts.py` 关联行为测试。完整原文仍由 ptradeAPI 项目维护，LAB 不依赖另一个项目才能运行普通 CI。

## 本次来源核对（2026-12-16）

本地 ptradeAPI 的四份主文档及三份财务文档与 LAB 记录的 SHA-256 全部一致。
四个版本的 API 名称集合、主签名、使用场景和行号也与 ptradeAPI 原文生成的 `docs/versions/api-inventory.json` 全部一致。

| 券商版本 | 主文档 | 版本号 | 主文档 SHA-256 |
| --- | --- | --- | --- |
| community | Ptrade社区.md | PBOXQT1.0V202202.00.005 | `58f74d8793b54519ce780e59356889b8def6c8914d8fdbc768c520a998a9d4ed` |
| guosheng | Ptrade国盛.md | PBOXQT1.0V202202.01.016 | `27c9ad5b53e4cfa1f14271fba515d6c846013c57eefb282b4cf0513cc0e2895f` |
| dongguan | Ptrade东莞.md | PBOXQT1.0V202202.01.041 | `b9df66601c3e71ed06264bb6d2848467f14643f05d5f9ac785e64e94a164a5f5` |
| shanxi | Ptrade山西.md | PBOXQT1.0V202202.03.000 | `3c92c7b6202a36c5eeb51e37f2efede93aa49ac44da3ef63778d2bcc749cdfce` |

哈希一致证明使用同一份存档，不代表文档是当前券商部署的最新版本，也不代表真实平台运行行为已经验证。

## 本次原文契约测试

实际运行 `tests/unit/test_ptrade_documented_versions.py`：373 项通过。
根据 JUnit 结果生成的回测 API 证据如下。

| 版本 | 原文回测 API 数 | 具有通过的原文场景 | 本地不支持 | 数据或模型缺口 |
| --- | ---: | ---: | ---: | ---: |
| community | 61 | 49 | 9 | 3 |
| guosheng | 56 | 45 | 5 | 6 |
| dongguan | 57 | 46 | 5 | 6 |
| shanxi | 64 | 51 | 10 | 3 |

四个版本的回测 API 在本次报告中均没有缺失入口或签名绑定缺口。
“具有通过的原文场景”只统计已列出的场景，不表示 API 全部参数、返回值和生命周期完全兼容。
该口径与[本地支持矩阵](PTrade_Backtest_API_Support_Matrix.md)的 full/partial 分类不同，不能合并成一个覆盖率。

## 每次修改的对照方式

1. 从[功能矩阵](FEATURES.md)定位功能编号，再确定券商、文档版本、频率和生命周期。
2. 核对对应原文：参数顺序和默认值、返回结构、日期包含规则、复权、撮合、调用阶段与示例。
   文档声明与示例冲突时记录冲突，保留未验证状态，不猜测唯一行为。
3. 上游文档更新时先核对 SHA-256 和 API 清单差异，再审阅变化的原文段落；同步更新固定元数据、版本契约及行为测试。
4. 运行原文契约与覆盖报告，并更新本地支持矩阵和相关功能行。整理后的参考页用于导航，具体契约依据仍须回到原文。

```bash
python -m pytest tests/unit/test_ptrade_documented_versions.py -q --junitxml=/tmp/ptrade-contracts.xml
python script/check_ptrade_api_coverage.py --junit /tmp/ptrade-contracts.xml --json /tmp/ptrade-coverage.json
make check-features
```

普通 CI 使用已固定的文档元数据，不能自动发现上游项目刚发生的文档变化；更新文档基线时必须显式执行来源对照。
