> **示例输出（示意）**：本地模拟中 deepseek-v4.1-flash 加载本 Skill 对两篇钙钛矿论文（10.3390/molecules31193485、10.3390/ma19194184，CC BY 4.0）构建的图谱报告（节点和边表为节选），不是平台正式案例结果。

# 文献知识图谱

- 生成：kg.py 1.0；节点 73，边 86，来源 2；位置 = 组织方段落 ID（PDF 输入时为页码 + 块 id）

## 来源

| source_id | DOI | 标题 | 作者数 | 许可 | 段落 | 文件（角色） |
|---|---|---|---|---|---|---|
| primary | 10.3390/molecules31193485 | Efficient and Ambient-Air Processed Perovskite Solar Cells Enabled by Adamantane | 14 | https://creativecommons.org/licenses/by/4.0/ | 38 | material.json（index）; primary-material.json（canonical） |
| secondary | 10.3390/ma19194184 | Synergistic Regulation of Ionic Defects Enabled by NdCl3 for Efficient and Stabl | 8 | https://creativecommons.org/licenses/by/4.0/ | 35 | material.json（index）; secondary-material.json（canonical）; secondary-publisher.xml（same paper, other format） |

## 节点

| id | 名称 | 类型 | 别名 | 来源 | 证据 |
|---|---|---|---|---|---|
| ADT | 1-adamantanethiol | Compound | ADT | primary | primary/abs-p1 «1-adamantanethiol (ADT)» |
| PCE | power conversion efficiency | Metric | PCE | primary secondary | primary/abs-p1 «power conversion efficiency of 23.9%» |
| S1:invPSC | inverted perovskite solar cells | Device |  | primary | primary/abs-p1 «inverted perovskite solar cells» |
| S1:dev_ADT | ADT-modified inverted devices | Device | ADT-treated device, inverted perovskite solar cells fabricated entirely in ambient air | primary | primary/sec1-molecules-31-03485-p2 «ADT-modified inverted devices fabricated in ambient air» |
| S1:control | control devices | Device | control device, best control device | primary | primary/sec1-molecules-31-03485-p2 «compared to the control devices» |
| MPP | maximum power point (MPP) tracking | Method | MPPT | primary | primary/abs-p1 «maximum power point (MPP) tracking under continuous illumination» |
| TA | transient absorption (TA) spectroscopy | Technique | TAS | primary | primary/abs-p1 «transient absorption (TA) spectroscopy» |
| THZTDS | terahertz time-domain spectroscopy (THz-TDS) | Technique | THz-TDS | primary | primary/abs-p1 «terahertz time-domain spectroscopy (THz-TDS)» |
| S1:ambientair | ambient air (20–25 °C, 40–60% RH) | Condition |  | primary | primary/abs-p1 «ambient air (20–25 °C, 40–60% RH)» |
| S1:stab400 | 400 h of maximum power point (MPP) tracking | Result |  | primary | primary/abs-p1 «maintaining superior performance during 400 h» |
| XPS | X-ray photoelectron spectroscopy (XPS) | Technique | XPS | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «high-resolution X-ray photoelectron spectroscopy (XPS)» |
| UPS | ultraviolet photoelectron spectroscopy (UPS) | Technique | UPS | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «ultraviolet photoelectron spectroscopy (UPS) measurements» |
| KPFM | Kelvin probe force microscopy (KPFM) | Technique | KPFM | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «Kelvin probe force microscopy (KPFM)» |
| XRD | X-ray diffraction (XRD) | Technique | XRD | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «X-ray diffraction (XRD) patterns» |
| AFM | atomic force microscopy (AFM) | Technique | AFM | primary | primary/sec2dot2-molecules-31-03485-p1 «atomic force microscopy (AFM)» |
| SEM | scanning electron microscopy (SEM) | Technique | SEM | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «scanning electron microscopy (SEM)» |
| S1:waterCA | water contact angle measurements | Method |  | primary | primary/sec2dot2-molecules-31-03485-p1 «water contact angle measurements» |
| S1:ADTfilm | ADT-treated film | Sample |  | primary | primary/sec2dot2-molecules-31-03485-p1 «ADT-treated film compared to pristine control» |
| S1:controlfilm | pristine control | Sample |  | primary | primary/sec2dot2-molecules-31-03485-p1 «negligible morphological changes compared to pristine control» |
| WF | work function | Property |  | primary secondary | primary/sec2dot2-molecules-31-03485-p1 «increase in the work function from 4.45 eV to 4.80 eV» |
| … | 共 73 行，此处节选前 20 行 |

## 边

| id | 头 | 关系 | 尾 | 强度 | 值/条件 | 证据 |
|---|---|---|---|---|---|---|
| P1-1 | ADT-modified inverted devices | has_value | power conversion efficiency | direct | 23.9% ambient air, inverted structure | primary/abs-p1 «achieve a power conversion efficiency of 23.9%» |
| P1-2 | ADT-modified inverted devices | uses | 1-adamantanethiol | direct |  | primary/abs-p1 «incorporating ADT achieve a power conversion efficiency of 23.9%» |
| P1-3 | ADT-modified inverted devices | improves | power conversion efficiency | direct | 23.9% | primary/sec1-molecules-31-03485-p2 «achieved a champion power conversion efficiency of 23.9%» |
| P1-4 | ADT-modified inverted devices | compared_with | control devices | direct |  | primary/sec1-molecules-31-03485-p2 «compared to the control devices» |
| P1-5 | ADT-modified inverted devices | improves | 400 h of maximum power point (MPP) tracking | direct | enhanced operational stability damp-heat conditions | primary/sec1-molecules-31-03485-p2 «enhanced operational stability under damp-heat conditions compared to the control devices» |
| P1-6 | ADT-modified inverted devices | measured_by | maximum power point (MPP) tracking | direct | 400 h continuous illumination; ambient air | primary/abs-p1 «during 400 h of maximum power point (MPP) tracking under continuous illumination» |
| P1-7 | ADT-modified inverted devices | measured_by | terahertz time-domain spectroscopy (THz-TDS) | direct |  | primary/abs-p1 «Beyond defect healing, the ADT treatment further modulates the interfacial energy-level alignment and optimizes charge c» |
| P1-8 | ADT-modified inverted devices | uses | ambient air (20–25 °C, 40–60% RH) | direct |  | primary/abs-p1 «fabricated entirely in ambient air» |
| P2-1 | ADT-treated film | measured_by | X-ray photoelectron spectroscopy (XPS) | direct |  | primary/sec2dot2-molecules-31-03485-p1 «XPS measurements were conducted on the Pb 4f and N 1s core levels» |
| P2-2 | ADT-treated film | measured_by | ultraviolet photoelectron spectroscopy (UPS) | direct |  | primary/sec2dot2-molecules-31-03485-p1 «ultraviolet photoelectron spectroscopy (UPS) measurements to examine the energy level alignment» |
| P2-3 | ADT-treated film | measured_by | Kelvin probe force microscopy (KPFM) | direct |  | primary/sec2dot2-molecules-31-03485-p1 «microscopic surface electrical properties were characterized by Kelvin probe force microscopy (KPFM)» |
| P2-4 | ADT-treated film | measured_by | X-ray diffraction (XRD) | direct |  | primary/sec2dot2-molecules-31-03485-p1 «X-ray diffraction (XRD) patterns confirm that the ADT modification does not alter the intrinsic crystal structure» |
| P2-5 | pristine control | measured_by | Kelvin probe force microscopy (KPFM) | direct |  | primary/sec2dot2-molecules-31-03485-p1 «The control film exhibits an average surface potential of approximately 1.38 V» |
| P2-6 | ADT-treated film | has_value | work function | direct | 4.80 eV UPS secondary electron cutoff 16.42 eV | primary/sec2dot2-molecules-31-03485-p1 «increase in the work function from 4.45 eV to 4.80 eV» |
| P2-7 | pristine control | has_value | work function | direct | 4.45 eV | primary/sec2dot2-molecules-31-03485-p1 «secondary electron cutoff edge shifts from 16.77 eV for the control» |
| P2-8 | ADT-treated film | improves | work function | direct | 4.45 eV to 4.80 eV | primary/sec2dot2-molecules-31-03485-p1 «pronounced increase in the work function from 4.45 eV to 4.80 eV» |
| P2-9 | 1-adamantanethiol | passivates | undercoordinated Pb2+ defects | direct | 表面亚单层覆盖 | primary/sec2dot2-molecules-31-03485-p1 «modulation of undercoordinated Pb2+ defects via coordination with the electron-rich functional groups» |
| P2-10 | ADT-treated film | improves | valence band maximum (VBM) | direct | 1.90 eV to 1.76 eV | primary/sec2dot2-molecules-31-03485-p1 «valence band maximum (VBM) exhibits a slight upshift from 1.90 eV to 1.76 eV» |
| P3-1 | ADT-treated film | measured_by | TRPL decay profiles | direct |  | primary/sec2dot3-molecules-31-03485-p1 «TRPL decay profiles of the control and ADT-treated films were measured» |
| P3-2 | ADT-treated film | measured_by | terahertz time-domain spectroscopy (THz-TDS) | direct |  | primary/sec2dot3-molecules-31-03485-p1 «transmitted terahertz peak-to-peak amplitude is markedly increased in the treated sample» |
| … | 共 86 行，此处节选前 20 行 |

## 跨篇对齐（合并 / 不得合并）

- merge：PCE — 同一光伏指标定义（AM1.5G 下 power conversion efficiency）；两篇数值各自绑定到各自器件，节点只共享概念
- merge：VOC — 同一指标 open-circuit voltage / VOC，仅大小写不同；数值分别来自 primary 1.165 V 与 secondary 1.172 V
- merge：JSC — 同一指标 short-circuit current density（Jsc/JSC）
- merge：FF — 同一指标 fill factor
- merge：EQE — 同一表征/指标 external quantum efficiency
- merge：VTFL — 同一指标 trap-filled limit voltage，两篇各自用 SCLC 测自己的样品；两篇数值 0.69→0.49 V 与 primary 仅定性下降，不合并数值
- merge：WF — 同一物理量 work function；primary 4.45→4.80 eV、secondary 3.92→4.25 eV，分别属于不同薄膜
- merge：VBM — 同一能带量 valence band maximum；两篇测量对象不同
- merge：CPD — 同一物理量 contact potential difference（KPFM 测得的接触电势差）
- merge：XPS — 同一表征方法名，不是同一次测量
- merge：UPS — 同一表征方法名（He I UPS）
- merge：KPFM — 同一表征方法名
- merge：XRD — 同一表征方法名
- merge：SEM — 同一表征方法名
- merge：PL — 同一表征方法类别（稳态/时间分辨 PL）
- merge：TRPL — 同一表征方法名（时间分辨 PL 衰减）
- merge：PCBM — 同一化合物（电子传输材料），两篇各自采购/使用，不是同一批样品；缩写与全称 [6,6]-phenyl-C61-butyric acid methyl ester 归并
- merge：BCP — 同一化合物 bathocuproine/BCP（界面层材料），不是同一瓶/同一膜
- merge：ITO — 同一电极材料 indium tin oxide；物理基底各自使用
- keep_separate：MPP — primary 的 MPP 追踪（400 h 连续光照）与 secondary 的 shelf storage/SPO（1000 s）不是同一测试协议；仅概念上相关，故 primary 侧的 MPP 节点保留为单篇方法节点，不与 secondary 稳定性测试合并
- keep_separate：S1:dev_ADT, S2:dev_ND — 两篇各自的冠军器件：结构（ITO/Me-4PACz/… 与 ITO/PTAA/…）、吸收层组分与添加剂均不同，不得合并为同一器件
- keep_separate：S1:control, S2:control — 各自的对照器件，属不同论文的不同样品
- keep_separate：S1:ADTfilm, S2:modfilm — 不同薄膜样品：primary 为 ADT 表面修饰膜，secondary 为 NdCl3 掺入前驱液的膜
- keep_separate：S1:absorber, S2:absorber — 吸收层化学组分不同（Cs0.05(FA0.98MA0.02)0.95Pb(I0.98Br0.02)3 vs Cs0.17FA0.83PbI1.8Br1.2，后者为宽带隙），是不同材料而非同一材料别名
- keep_separate：S1:stab400, S2:stab1680 — 稳定性结果分别在 400 h 连续 MPP 光照与 1680 h 常温货架存储条件下获得，保留率 95% 与 92.5% 属不同条件，不可合成单一稳定性结论
- keep_separate：S1:ambientair, S2:shelfcond — 条件不同：primary 为成膜/器件制备环境 20–25 °C、40–60% RH；secondary 为存储环境 ~25 °C、~20% RH
- keep_separate：ADT, NDCL3 — 两种不同添加剂（笼状硫醇 vs 稀土氯化物），浓度 1 mg/mL 与 0.5 mg/mL，作用机制不同；不得归为同一“添加剂”实体
- merge：PCE — 同一标准光伏效率指标定义（AM1.5G 下的 PCE），数值按各篇分别记录
- merge：XPS — 同一表征方法名（XPS）；两篇为各自独立测量，不是同一批样品
- merge：UPS — 同一表征方法名（紫外光电子能谱 UPS），两篇各自测量自己的膜
- merge：KPFM — 同一表征方法名（开尔文探针力显微镜），不是同一次测量
- merge：XRD — 同一表征方法名（X 射线衍射），两篇样品与图谱不同
- merge：SEM — 同一表征方法名（扫描电镜），两篇样品不同
- merge：WF — 同一物理量（功函数），各篇自有数值
- merge：VBM — 同一能带位置量（价带顶），不是同一次测量
- merge：PL — 同一表征方法类别（稳态/时间分辨荧光）；两篇各自测量
- merge：TRPL — 同一时间分辨荧光衰减表征方法名
- merge：VOC — 同一光伏电压指标（开路电压）的定义；具体数值按各篇器件分别记录，不合并数值
- merge：PCBM — 同一化合物（电子传输材料 PCBM）；两篇只是同名材料，不是同一批样品/同一器件
- merge：BCP — 同一化合物 bathocuproine（BCP），概念级共享
- merge：ITO — 同一电极材料（氧化铟锡）；物理基底各篇各自使用
- merge：FF — 同一光伏填充因子指标，数值各篇记录
- merge：JSC — 同一光伏短路电流密度指标
- merge：EQE — 同一光伏外量子效率指标/表征
- merge：VTFL — 同一缺陷态表征指标（陷阱填充极限电压）
- merge：SCLC — 同一表征方法名（space-charge-limited current 分析）；两篇各自在自有器件上测量，不是同一次测量
- merge：CPD — 同一物理量（接触电势差）的通用概念；两篇各自独立测量

## 查询

### Q1 哪些化合物类添加剂提升了效率指标？各自数值与条件是什么？

`{"relation": ["improves"], "head_type": "Compound"}`

- S1-2: NdCl3 -[improves]-> power conversion efficiency  (19.87% secondary/abs-p1: "the NdCl3-modified device achieves the highest power conversion efficiency of 19.87%")
- S1-6: NdCl3 -[improves]-> grain growth  ( secondary/sec1-materials-19-04184-p4: "synergistic regulation promotes grain growth")

### Q2 两篇器件记录的效率与光伏指标数值分别是多少（PCE/Voc/Jsc/FF）？

`{"relation": ["has_value"], "tail_type": "Metric"}`

- P1-1: ADT-modified inverted devices -[has_value]-> power conversion efficiency  (23.9% primary/abs-p1: "achieve a power conversion efficiency of 23.9%")
- P3-3: ADT-treated film -[has_value]-> absolute photoluminescence quantum yield (PLQY)  (8.2% primary/sec2dot3-molecules-31-03485-p1: "PLQY of 4.2%, which is nearly doubled to 8.2% upon ADT treatment")
- P3-4: pristine control -[has_value]-> absolute photoluminescence quantum yield (PLQY)  (4.2% primary/sec2dot3-molecules-31-03485-p1: "the control film exhibits a PLQY of 4.2%")
- P3-6: ADT-modified inverted devices -[has_value]-> open-circuit voltage (Voc)  (1.17 V primary/sec2dot3-molecules-31-03485-p1: "open-circuit voltage (Voc), which increases from 1.16 V to 1.17 V")
- P4-1: ADT-modified inverted devices -[has_value]-> fill factor (FF)  (83.4% primary/sec2dot4-molecules-31-03485-p1: "a fill factor (FF) of 83.4%")
- P4-2: ADT-modified inverted devices -[has_value]-> short-circuit current density (Jsc)  (24.46 mA cm−2 primary/sec2dot4-molecules-31-03485-p1: "a short-circuit current density (Jsc) of 24.46 mA cm−2")
- P4-4: control devices -[has_value]-> power conversion efficiency  (23.5% primary/sec2dot4-molecules-31-03485-p1: "the best control device, which yielded a PCE of 23.5%")
- P4-9: ADT-treated champion device -[has_value]-> power conversion efficiency  (23.91% primary/sec2dot4-molecules-31-03485-p1: "The ADT-treated champion device achieved a PCE of 23.91%")
- S1-1: NdCl3-modified device -[has_value]-> power conversion efficiency  (19.87% secondary/abs-p1: "highest power conversion efficiency of 19.87%")
- S3-2: control device -[has_value]-> power conversion efficiency  (18.19% secondary/sec3-materials-19-04184-p13: "The control device exhibits a maximum power conversion efficiency (PCE) of 18.19%")
- S3-3: NdCl3-modified device -[has_value]-> short-circuit current density (Jsc)  (20.91 mA cm−2 secondary/sec3-materials-19-04184-p13: "a JSC of 20.91 mA cm−2")
- S3-4: NdCl3-modified device -[has_value]-> open-circuit voltage (Voc)  (1.172 V secondary/sec3-materials-19-04184-p13: "a VOC of 1.172 V, and an FF of 81.12%")
- S3-5: NdCl3-modified device -[has_value]-> fill factor (FF)  (81.12% secondary/sec3-materials-19-04184-p13: "an FF of 81.12%")

### Q3 两篇共同涉及的材料、指标或表征方法有哪些（跨篇共享概念）？

`{"shared": true}`

- PCE [Metric] power conversion efficiency  (primary/abs-p1: "power conversion efficiency of 23.9%")
- XPS [Technique] X-ray photoelectron spectroscopy (XPS)  (primary/sec2dot2-molecules-31-03485-p1: "high-resolution X-ray photoelectron spectroscopy (XPS)")
- UPS [Technique] ultraviolet photoelectron spectroscopy (UPS)  (primary/sec2dot2-molecules-31-03485-p1: "ultraviolet photoelectron spectroscopy (UPS) measurements")
- KPFM [Technique] Kelvin probe force microscopy (KPFM)  (primary/sec2dot2-molecules-31-03485-p1: "Kelvin probe force microscopy (KPFM)")
- XRD [Technique] X-ray diffraction (XRD)  (primary/sec2dot2-molecules-31-03485-p1: "X-ray diffraction (XRD) patterns")
- SEM [Technique] scanning electron microscopy (SEM)  (primary/sec2dot2-molecules-31-03485-p1: "scanning electron microscopy (SEM)")
- WF [Property] work function  (primary/sec2dot2-molecules-31-03485-p1: "increase in the work function from 4.45 eV to 4.80 eV")
- VBM [Property] valence band maximum (VBM)  (primary/sec2dot2-molecules-31-03485-p1: "valence band maximum (VBM) exhibits a slight upshift")
- PL [Technique] photoluminescence (PL/TRPL) measurements  (primary/sec2dot3-molecules-31-03485-p1: "photoluminescence (PL/TRPL) measurements")
- TRPL [Technique] TRPL decay profiles  (primary/sec2dot3-molecules-31-03485-p1: "TRPL decay profiles of the control and ADT-treated films were measured")
- VOC [Metric] open-circuit voltage (Voc)  (primary/sec2dot3-molecules-31-03485-p1: "open-circuit voltage (Voc), which increases from 1.16 V to 1.17 V")
- PCBM [Compound] PCBM  (primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer")
- BCP [Compound] BCP  (primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer")
- ITO [Material] ITO  (primary/sec2dot4-molecules-31-03485-p1: "ITO/Me-4PACz/perovskite/ADT/PCBM/BCP/Ag")
- FF [Metric] fill factor (FF)  (primary/sec2dot4-molecules-31-03485-p1: "a fill factor (FF) of 83.4%")
- JSC [Metric] short-circuit current density (Jsc)  (primary/sec2dot4-molecules-31-03485-p1: "a short-circuit current density (Jsc) of 24.46 mA cm−2")
- EQE [Metric] external quantum efficiency (EQE)  (primary/sec2dot4-molecules-31-03485-p1: "external quantum efficiency (EQE) measurements")
- VTFL [Metric] trap-filled limit voltage (VTFL)  (primary/sec2dot4-molecules-31-03485-p1: "reduction in the trap-filled limit voltage (VTFL)")
- SCLC [Technique] SCLC analysis  (primary/sec2dot4-molecules-31-03485-p1: "SCLC analysis reveals a prominent reduction")
- CPD [Property] contact potential difference (CPD)  (secondary/sec3-materials-19-04184-p4: "the contact potential difference (CPD) of the modified film decreases")

### Q4 第二篇 NdCl3 的稳定性测试条件与结果是什么？

`{"entity": "S2:stab1680", "hops": 1, "direction": "in"}`

- S1-7: NdCl3-modified device -[has_value]-> 1680 h of ambient shelf storage  (92.5% of initial efficiency secondary/abs-p1: "retains 92.5% of its initial efficiency after 1680 h of ambient shelf storage")
- S3-14: control device -[has_value]-> 1680 h of ambient shelf storage  (<84.0% of initial efficiency secondary/sec3-materials-19-04184-p14: "the control device retains less than 84.0% of its initial efficiency")

### Q5 第一篇 ADT 器件的稳定性测试条件与结果是什么？

`{"entity": "S1:stab400", "hops": 1, "direction": "in"}`

- P1-5: ADT-modified inverted devices -[improves]-> 400 h of maximum power point (MPP) tracking  (enhanced operational stability primary/sec1-molecules-31-03485-p2: "enhanced operational stability under damp-heat conditions compared to the control devices")
- P4-13: ADT-modified inverted devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (>95% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "retains over 95% of its initial PCE after 400 h of continuous operation")
- P4-14: control devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (~90% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "the control device retains approximately 90% of its initial PCE")
- P5-4: dual-action modifier -[supports, hypothesis]-> 400 h of maximum power point (MPP) tracking  ( primary/sec5-molecules-31-03485-p2: "retaining over 95% of their initial efficiency after 400 h")
- 不确定的边（hypothesis/indirect/cited）：P5-4

### Q6 两篇共用的电子传输材料 PCBM 如何连到效率指标（跨篇路径）？

`{"path": ["PCBM", "PCE"]}`

- P1-1: ADT-modified inverted devices -[has_value]-> power conversion efficiency  (23.9% primary/abs-p1: "achieve a power conversion efficiency of 23.9%")
- P4-6: ADT-modified inverted devices -[uses]-> PCBM  ( primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer (ETL)")

### Q7 ADT 的两跳邻域（它改/降了哪些性质与指标）？

`{"entity": "ADT", "hops": 2}`

- P1-2: ADT-modified inverted devices -[uses]-> 1-adamantanethiol  ( primary/abs-p1: "incorporating ADT achieve a power conversion efficiency of 23.9%")
- P2-9: 1-adamantanethiol -[passivates]-> undercoordinated Pb2+ defects  ( primary/sec2dot2-molecules-31-03485-p1: "modulation of undercoordinated Pb2+ defects via coordination with the electron-rich functional groups")
- P4-11: 1-adamantanethiol -[reduces]-> trap-filled limit voltage (VTFL)  ( primary/sec2dot4-molecules-31-03485-p1: "SCLC analysis reveals a prominent reduction in the trap-filled limit voltage (VTFL) upon ADT treatment")
- P5-3: 1-adamantanethiol -[reduces, hypothesis]-> moisture degradation  ( primary/sec5-molecules-31-03485-p2: "hydrophobic barrier against moisture degradation")
- P1-1: ADT-modified inverted devices -[has_value]-> power conversion efficiency  (23.9% primary/abs-p1: "achieve a power conversion efficiency of 23.9%")
- P1-3: ADT-modified inverted devices -[improves]-> power conversion efficiency  (23.9% primary/sec1-molecules-31-03485-p2: "achieved a champion power conversion efficiency of 23.9%")
- P1-4: ADT-modified inverted devices -[compared_with]-> control devices  ( primary/sec1-molecules-31-03485-p2: "compared to the control devices")
- P1-5: ADT-modified inverted devices -[improves]-> 400 h of maximum power point (MPP) tracking  (enhanced operational stability primary/sec1-molecules-31-03485-p2: "enhanced operational stability under damp-heat conditions compared to the control devices")
- P1-6: ADT-modified inverted devices -[measured_by]-> maximum power point (MPP) tracking  (400 h primary/abs-p1: "during 400 h of maximum power point (MPP) tracking under continuous illumination")
- P1-7: ADT-modified inverted devices -[measured_by]-> terahertz time-domain spectroscopy (THz-TDS)  ( primary/abs-p1: "Beyond defect healing, the ADT treatment further modulates the interfacial energy-level alignment and optimizes charge carrier extraction an")
- P1-8: ADT-modified inverted devices -[uses]-> ambient air (20–25 °C, 40–60% RH)  ( primary/abs-p1: "fabricated entirely in ambient air")
- P3-6: ADT-modified inverted devices -[has_value]-> open-circuit voltage (Voc)  (1.17 V primary/sec2dot3-molecules-31-03485-p1: "open-circuit voltage (Voc), which increases from 1.16 V to 1.17 V")
- P3-7: ADT-modified inverted devices -[improves]-> open-circuit voltage (Voc)  (1.16 V to 1.17 V primary/sec2dot3-molecules-31-03485-p1: "corresponding enhancement in the device’s open-circuit voltage (Voc)")
- P3-10: ADT-treated film -[reduces]-> undercoordinated Pb2+ defects  ( primary/sec2dot3-molecules-31-03485-p1: "effectively reduces the density of surface trap states")
- P4-1: ADT-modified inverted devices -[has_value]-> fill factor (FF)  (83.4% primary/sec2dot4-molecules-31-03485-p1: "a fill factor (FF) of 83.4%")
- P4-2: ADT-modified inverted devices -[has_value]-> short-circuit current density (Jsc)  (24.46 mA cm−2 primary/sec2dot4-molecules-31-03485-p1: "a short-circuit current density (Jsc) of 24.46 mA cm−2")
- P4-5: ADT-modified inverted devices -[outperforms]-> control devices  (PCE 23.9% vs 23.5% primary/sec2dot4-molecules-31-03485-p1: "This represents a marked improvement over the best control device")
- P4-6: ADT-modified inverted devices -[uses]-> PCBM  ( primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer (ETL)")
- P4-7: ADT-modified inverted devices -[uses]-> Me-4PACz  ( primary/sec2dot4-molecules-31-03485-p1: "Me-4PACz serves as the hole transport layer (HTL)")
- P4-12: ADT-modified inverted devices -[measured_by]-> external quantum efficiency (EQE)  ( primary/sec2dot4-molecules-31-03485-p1: "external quantum efficiency (EQE) measurements (Figure S9)")
- P4-13: ADT-modified inverted devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (>95% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "retains over 95% of its initial PCE after 400 h of continuous operation")
- P4-15: ADT-modified inverted devices -[measured_by]-> current density–voltage (J–V) curves  (AM 1.5G primary/sec2dot4-molecules-31-03485-p1: "J–V) curves of the best-performing control and ADT-treated devices")
- S3-7: NdCl3 -[reduces]-> trap-filled limit voltage (VTFL)  (0.69 V to 0.49 V secondary/sec3-materials-19-04184-p11: "the VTFL of the control device is 0.69 V, which decreases to 0.49 V after NdCl3 modification")
- 不确定的边（hypothesis/indirect/cited）：P5-3

### Q8 文中与 stability / 400 h / 1680 h 有关的证据出现在哪里？

`{"text": "stability|1680 h|400 h"}`

- P1-5: ADT-modified inverted devices -[improves]-> 400 h of maximum power point (MPP) tracking  (enhanced operational stability primary/sec1-molecules-31-03485-p2: "enhanced operational stability under damp-heat conditions compared to the control devices")
- P1-6: ADT-modified inverted devices -[measured_by]-> maximum power point (MPP) tracking  (400 h primary/abs-p1: "during 400 h of maximum power point (MPP) tracking under continuous illumination")
- P4-13: ADT-modified inverted devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (>95% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "retains over 95% of its initial PCE after 400 h of continuous operation")
- P5-4: dual-action modifier -[supports, hypothesis]-> 400 h of maximum power point (MPP) tracking  ( primary/sec5-molecules-31-03485-p2: "retaining over 95% of their initial efficiency after 400 h")
- S1-7: NdCl3-modified device -[has_value]-> 1680 h of ambient shelf storage  (92.5% of initial efficiency secondary/abs-p1: "retains 92.5% of its initial efficiency after 1680 h of ambient shelf storage")
- S1-8: NdCl3-modified device -[evaluated_on]-> ambient shelf storage (~25 °C, ~20% RH)  ( secondary/abs-p1: "1680 h of ambient shelf storage (~25 °C, ~20% RH)")
- 不确定的边（hypothesis/indirect/cited）：P5-4

### Q9 图中有哪些对比关系（同篇对照器件/薄膜的比较）？

`{"relation": ["compared_with"]}`

- P1-4: ADT-modified inverted devices -[compared_with]-> control devices  ( primary/sec1-molecules-31-03485-p2: "compared to the control devices")
- S3-16: NdCl3-modified device -[compared_with]-> control device  (平均 PCE 19.42 ± 0.46% vs 17.05 ± 0.92% secondary/sec3-materials-19-04184-p13: "The control devices exhibit an average PCE of 17.05 ± 0.92%, while the modified devices deliver an average PCE of 19.42 ± 0.46%")

### Q10 跨篇共用的电子传输材料 PCBM 被两篇哪些器件使用（两跳邻域）？

`{"entity": "PCBM", "hops": 2}`

- P4-6: ADT-modified inverted devices -[uses]-> PCBM  ( primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer (ETL)")
- S3-17: NdCl3-modified device -[uses]-> PCBM  (PCBM 电子传输层（浓度见 sec2dot2 制备段） secondary/sec3-materials-19-04184-p1: "ITO/PTAA/perovskite (w or w/o NdCl3)/PCBM/BCP/Ag")
- P1-1: ADT-modified inverted devices -[has_value]-> power conversion efficiency  (23.9% primary/abs-p1: "achieve a power conversion efficiency of 23.9%")
- P1-2: ADT-modified inverted devices -[uses]-> 1-adamantanethiol  ( primary/abs-p1: "incorporating ADT achieve a power conversion efficiency of 23.9%")
- P1-3: ADT-modified inverted devices -[improves]-> power conversion efficiency  (23.9% primary/sec1-molecules-31-03485-p2: "achieved a champion power conversion efficiency of 23.9%")
- P1-4: ADT-modified inverted devices -[compared_with]-> control devices  ( primary/sec1-molecules-31-03485-p2: "compared to the control devices")
- P1-5: ADT-modified inverted devices -[improves]-> 400 h of maximum power point (MPP) tracking  (enhanced operational stability primary/sec1-molecules-31-03485-p2: "enhanced operational stability under damp-heat conditions compared to the control devices")
- P1-6: ADT-modified inverted devices -[measured_by]-> maximum power point (MPP) tracking  (400 h primary/abs-p1: "during 400 h of maximum power point (MPP) tracking under continuous illumination")
- P1-7: ADT-modified inverted devices -[measured_by]-> terahertz time-domain spectroscopy (THz-TDS)  ( primary/abs-p1: "Beyond defect healing, the ADT treatment further modulates the interfacial energy-level alignment and optimizes charge carrier extraction an")
- P1-8: ADT-modified inverted devices -[uses]-> ambient air (20–25 °C, 40–60% RH)  ( primary/abs-p1: "fabricated entirely in ambient air")
- P3-6: ADT-modified inverted devices -[has_value]-> open-circuit voltage (Voc)  (1.17 V primary/sec2dot3-molecules-31-03485-p1: "open-circuit voltage (Voc), which increases from 1.16 V to 1.17 V")
- P3-7: ADT-modified inverted devices -[improves]-> open-circuit voltage (Voc)  (1.16 V to 1.17 V primary/sec2dot3-molecules-31-03485-p1: "corresponding enhancement in the device’s open-circuit voltage (Voc)")
- P4-1: ADT-modified inverted devices -[has_value]-> fill factor (FF)  (83.4% primary/sec2dot4-molecules-31-03485-p1: "a fill factor (FF) of 83.4%")
- P4-2: ADT-modified inverted devices -[has_value]-> short-circuit current density (Jsc)  (24.46 mA cm−2 primary/sec2dot4-molecules-31-03485-p1: "a short-circuit current density (Jsc) of 24.46 mA cm−2")
- P4-5: ADT-modified inverted devices -[outperforms]-> control devices  (PCE 23.9% vs 23.5% primary/sec2dot4-molecules-31-03485-p1: "This represents a marked improvement over the best control device")
- P4-7: ADT-modified inverted devices -[uses]-> Me-4PACz  ( primary/sec2dot4-molecules-31-03485-p1: "Me-4PACz serves as the hole transport layer (HTL)")
- P4-12: ADT-modified inverted devices -[measured_by]-> external quantum efficiency (EQE)  ( primary/sec2dot4-molecules-31-03485-p1: "external quantum efficiency (EQE) measurements (Figure S9)")
- P4-13: ADT-modified inverted devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (>95% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "retains over 95% of its initial PCE after 400 h of continuous operation")
- P4-15: ADT-modified inverted devices -[measured_by]-> current density–voltage (J–V) curves  (AM 1.5G primary/sec2dot4-molecules-31-03485-p1: "J–V) curves of the best-performing control and ADT-treated devices")
- S1-1: NdCl3-modified device -[has_value]-> power conversion efficiency  (19.87% secondary/abs-p1: "highest power conversion efficiency of 19.87%")
- S1-3: NdCl3-modified device -[uses]-> NdCl3  (0.5 mg mL−1 secondary/sec2dot2-materials-19-04184-p1: "NdCl3 was added to the precursor solution at a concentration of 0.5 mg mL−1")
- S1-7: NdCl3-modified device -[has_value]-> 1680 h of ambient shelf storage  (92.5% of initial efficiency secondary/abs-p1: "retains 92.5% of its initial efficiency after 1680 h of ambient shelf storage")
- S1-8: NdCl3-modified device -[evaluated_on]-> ambient shelf storage (~25 °C, ~20% RH)  ( secondary/abs-p1: "1680 h of ambient shelf storage (~25 °C, ~20% RH)")
- S1-9: NdCl3-modified device -[uses]-> PTAA  ( secondary/sec2dot2-materials-19-04184-p1: "A chlorobenzene solution of PTAA (1.5 mg mL−1) was deposited onto the ITO substrates")
- S1-10: NdCl3-modified device -[uses]-> Cs0.17FA0.83PbI1.8Br1.2  (Cs0.17FA0.83PbI1.8Br1.2 secondary/sec2dot2-materials-19-04184-p1: "The perovskite layer (Cs0.17FA0.83PbI1.8Br1.2) was deposited")

## 未报告

- 两篇均只测试未封装器件（unencapsulated），未报告封装器件的稳定性数据
- 未提供原始 J-V/EQE 曲线数据点、Table S1/S2 与补充图表（Figure S1–S15）本身，正文仅引用其数值；本包不含补充材料，因此不推断图中数值
- 本包无 PDF 页码；位置一律为组织方 JATS 段落 ID，不声称对应任何 PDF 页面
- secondary 未报告长时间（>1000 s）连续 MPP 光照追踪，只报告 1000 s SPO 与 1680 h 常温存储
- primary 未报告吸收层带隙数值与 Nd 类掺杂对照；secondary 未报告 ADT 类硫醇对照
- 两篇之间没有任何共同样品或直接对照实验，因此不存在直接的跨篇实验比较结果
- secondary 仅报告单一 NdCl3 浓度（0.5 mg mL−1），未报告浓度系列；primary 报告 1 mg/mL 与 0.5 mg/mL 两组，但未给出每组器件数的逐条数值
- 两篇均未报告封装/湿热（damp-heat）标准协议（如 IEC 61215）的量化条件

## 冲突

- primary 内部数值不一致：正文称 0.5 mg/mL ADT 组“champion PCE was slightly improved to 21.71%, compared with 21.33% for the freshly prepared control”，并称“PCE remained essentially comparable between the two groups”；但同节 1 mg/mL 组的冠军/对照为 23.9%/23.5%。两组绝对值差异达约 2 个百分点，作者未解释批次差异，按原文两处均引用（primary/sec2dot4-molecules-31-03485-p1）
- primary 内部精度差异：摘要与 sec2dot3 报 Voc“increases from 1.16 V to 1.17 V”，sec2dot4 报冠军器件 Voc 1.165 V、对照 1.157 V；数值方向一致但精度与四舍五入不同（primary/abs-p1 vs primary/sec2dot4-molecules-31-03485-p1）
- secondary 内部表述强弱不一致：结论段称 Nd3+“may contribute to hindering ionic migration”，摘要称“Structural analyses suggest…may contribute to restricting their migration”，而 sec3-p14 明确写“The possible restriction of halide-ion migration by interstitial Nd3+, while not directly measured”；作者自述该项未被直接测量，故相关机理解释按推测处理（secondary/abs-p1、secondary/sec3-materials-19-04184-p14）
- 跨篇“同名词”冲突（不得合并）：两篇的“control device / control film”是两个不同实验的对照样品，数值（23.5% vs 18.19%，mobility 等）不可互换；已在 alignment 中 keep_separate

## 不确定

- 跨篇合并仅为概念级（指标定义、化合物名、表征方法名）；不表示两篇使用了同一样品、同一器件或同一测试条件
- PCE 23.9%（primary）与 19.87%（secondary）不可直接比较：吸收层带隙与组分不同（后者为宽带隙 >1.65 eV），且器件结构不同（两篇无共同样品，故只记录对齐决定，不建跨篇 compared_with 边）
- primary 的 ADT 作用机理（疏水屏障→水分阻挡→稳定性）在原文中以 may/hypothesize 表述，对应的 reduces 边标为 hypothesis，不是直接测量
- secondary 明确指出 interstitial Nd3+ 限制卤素迁移“not directly measured”，因此该机理只能作为推测保留
- VTFL 与陷阱密度为 secondary 用公式换算（ε=8.0, L=500 nm）得到，公式在本包中被线性化为纯文本，参数按原文抄录，无法独立复算
- primary 摘要/正文报 Voc 由 1.16 V 升至 1.17 V，而光伏章节的冠军值为 1.165 V（对照 1.157 V）；两处均为原文表述，精度不同，未合并为一个数值
- 实体覆盖以正文与图题为限；作者贡献、基金等后置部分按 Skill 规则未抽取

## 核验

- 证据 181 条，引文核验通过 180（另有 1 条由脚本从段落中逐字选句）
- 未解决 CHECK 0，REVIEW 20，自动修复 3
