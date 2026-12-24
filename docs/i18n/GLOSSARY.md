# OpenInsure Multi-Language Insurance Glossary (`en` / `ja` / `zh-CN`)

This glossary is the single source of truth for insurance domain terminology across OpenInsure's frontend dashboard, backend APIs, generated policy documents, AI agent outputs, and knowledge base.

## Conventions

1. **Supported Locales**: `en` (English, default fallback), `ja` (日本語), `zh-CN` (简体中文).
2. **International Acronyms**: Keep widely recognized industry/regulatory acronyms (`MGA`, `ACORD`, `FNOL`, `GDPR`, `EU AI Act`, `IBNR`, `SIC`, `KYC`, `SSO`) with localized explanations on first/contextual mention.
3. **Structured Codes & Enums**: API status codes, enum values, JSON keys, and database slugs always remain in English (e.g., `bound`, `quoted`, `referred`, `declined`, `NOT_FOUND`). Only human-facing labels and narratives are translated.
4. **Currency**: Always display monetary values in the policy/product's actual currency (`USD`, `JPY`, `CNY`, etc.) using locale-aware number/currency formatting. Never convert or change the currency symbol based on UI language.

---

## Core Insurance Domain Terms

| English (`en`) | 日本語 (`ja`) | 简体中文 (`zh-CN`) | Notes |
| :--- | :--- | :--- | :--- |
| Submission | 引受申込 | 投保申请 | Application/intake for coverage |
| Underwriting | 引受審査 | 核保 | Risk assessment & pricing process |
| Underwriter | 引受担当者 | 核保人 | |
| Chief Underwriting Officer (CUO) | 最高引受責任者（CUO） | 首席核保官（CUO） | |
| Policy | 保険証券 | 保单 | Insurance contract once bound |
| Policyholder / Named Insured | 契約者 / 記名被保険者 | 投保人 / 记名被保险人 | |
| Quote | 見積 | 报价 | |
| Bind / Bound | 引受確定 / 契約成立 | 承保 / 已承保 | |
| Decline / Declined | 引受謝絶 / 謝絶済 | 拒保 / 已拒保 | |
| Refer / Referred | 上位審査回付 / 回付済 | 转人工核保 / 已转核 | |
| Endorsement | 裏書（異動） | 批单 | Mid-term policy modification |
| Renewal | 更改（更新） | 续保 | |
| Cancellation | 解約 | 退保 / 注销 | |
| Claim | 保険金請求 | 理赔 | |
| FNOL (First Notice of Loss) | 事故第一報（FNOL） | 首次报案（FNOL） | Initial loss report |
| Adjuster | 損害調査員 | 理赔查勘员 / 理算师 | |
| Reserve | 支払備金 | 准备金 | Estimated claim liability |
| IBNR | IBNR備金（既発生未報告損害） | 已发生未报告准备金（IBNR） | |
| Loss Ratio | 損害率 | 赔付率 | |
| Combined Ratio | コンバインド・レシオ | 综合成本率 | |
| Premium | 保険料 | 保费 | |
| Earned Premium | 既経過保険料 | 已赚保费 | |
| Written Premium | 収入保険料 | 签单保费 | |
| Deductible / Retention | 免責金額 / 自己負担額 | 免赔额 / 自留额 | |
| Limit | 支払限度額 | 赔偿限额 | |
| Sublimit | サブリミット（縮小限度額） | 分项限额 | |
| Coverage | 補償内容 | 保障责任 / 险别 | |
| Exclusion | 免責事由 | 除外责任 | |
| Broker | ブローカー（保険仲立人） | 保险经纪人 | |
| MGA (Managing General Agent) | MGA（管理総代理店） | MGA（管理总代理） | |
| Bordereaux | ボルデロー（業務明細表） | 业务清单（Bordereaux） | |
| Reinsurance | 再保険 | 再保险 | |
| Treaty Reinsurance | 特約再保険 | 合约再保险 | |
| Facultative Reinsurance | 任意再保険 | 临分再保险 | |
| Cession | 出再 | 分出业务 | |
| Actuarial | アクチュアリー / 数理 | 精算 | |
| Escalation | エスカレーション | 升级审批 | Human-in-the-loop review |
| Authority Limit | 引受権限額 | 核保授权额度 | |
| Decision Record | AI判断記録 | AI 决策记录 | EU AI Act Art. 12/13/14 |
| Bias Monitoring | バイアス監視 | 偏差监控 | |
| Knowledge Base / Graph | ナレッジベース | 知识库 | |

---

## Lines of Business (LOB)

| Slug | English (`en`) | 日本語 (`ja`) | 简体中文 (`zh-CN`) |
| :--- | :--- | :--- | :--- |
| `cyber` | Cyber Liability | サイバー賠償責任保険 | 网络安全责任险 |
| `professional_liability` | Professional Liability | 専門職業人賠償責任保険 | 职业责任险 |
| `dnol` | Directors & Officers | 会社役員賠償責任保険（D&O） | 董监高责任险（D&O） |
| `epli` | Employment Practices | 雇用慣行賠償責任保険（EPLI） | 雇佣行为责任险（EPLI） |
| `general_liability` | General Liability | 施設所有管理者賠償責任保険 | 商业综合责任险 |
| `tech_eo` | Technology E&O | テクノロジーE&O保険 | 科技职业责任险（Tech E&O） |
| `commercial_property` | Commercial Property | 企業財産保険 | 商业财产险 |
| `mpl` | Medical Professional Liability | 医療過誤賠償責任保険 | 医疗职业责任险 |
| `commercial_auto` | Commercial Auto | 法人自動車保険 | 商业车险 |
| `workers_comp` | Workers' Compensation | 労働者災害補償保険 | 工伤赔偿保险 |
| `bop` | Business Owner's Policy | 事業者総合保険（BOP） | 中小企业综合险（BOP） |
| `umbrella` | Umbrella / Excess | アンブレラ・超過賠償責任保険 | 伞式/超额责任险 |
| `product_liability` | Product Liability | 生産物賠償責任保険（PL） | 产品责任险 |
| `fiduciary` | Fiduciary Liability | 受託者賠償責任保険 | 受托人责任险 |
| `crime` | Crime | 犯罪保険 | 商业犯罪险 |
| `marine` | Marine | 海上保険 | 货运/水险 |
| `aviation` | Aviation | 航空保険 | 航空险 |
| `environmental` | Environmental | 環境汚染賠償責任保険 | 环境污染责任险 |

---

## Policy Documents

| Document Type | English (`en`) | 日本語 (`ja`) | 简体中文 (`zh-CN`) |
| :--- | :--- | :--- | :--- |
| `declaration` | Declarations Page | 保険証券明細表（Declarations） | 保单声明页 |
| `certificate` | Certificate of Insurance | 付保証明書（COI） | 保险凭证 |
| `schedule` | Coverage Schedule | 補償一覧表 | 保障责任明细表 |
