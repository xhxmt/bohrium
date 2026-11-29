> 示例输出（示意）

## Q1 哪些化合物类添加剂提升了效率指标？各自数值与条件是什么？

```json
{"relation": ["improves"], "head_type": "Compound"}
```

- S1-2: NdCl3 -[improves]-> power conversion efficiency  (19.87% secondary/abs-p1: "the NdCl3-modified device achieves the highest power conversion efficiency of 19.87%")
- S1-6: NdCl3 -[improves]-> grain growth  ( secondary/sec1-materials-19-04184-p4: "synergistic regulation promotes grain growth")

## Q2 两篇器件记录的效率与光伏指标数值分别是多少（PCE/Voc/Jsc/FF）？

```json
{"relation": ["has_value"], "tail_type": "Metric"}
```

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

## Q3 两篇共同涉及的材料、指标或表征方法有哪些（跨篇共享概念）？

```json
{"shared": true}
```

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

## Q4 第二篇 NdCl3 的稳定性测试条件与结果是什么？

```json
{"entity": "S2:stab1680", "hops": 1, "direction": "in"}
```

- S1-7: NdCl3-modified device -[has_value]-> 1680 h of ambient shelf storage  (92.5% of initial efficiency secondary/abs-p1: "retains 92.5% of its initial efficiency after 1680 h of ambient shelf storage")
- S3-14: control device -[has_value]-> 1680 h of ambient shelf storage  (<84.0% of initial efficiency secondary/sec3-materials-19-04184-p14: "the control device retains less than 84.0% of its initial efficiency")

## Q5 第一篇 ADT 器件的稳定性测试条件与结果是什么？

```json
{"entity": "S1:stab400", "hops": 1, "direction": "in"}
```

- P1-5: ADT-modified inverted devices -[improves]-> 400 h of maximum power point (MPP) tracking  (enhanced operational stability primary/sec1-molecules-31-03485-p2: "enhanced operational stability under damp-heat conditions compared to the control devices")
- P4-13: ADT-modified inverted devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (>95% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "retains over 95% of its initial PCE after 400 h of continuous operation")
- P4-14: control devices -[has_value]-> 400 h of maximum power point (MPP) tracking  (~90% of initial PCE after 400 h primary/sec2dot4-molecules-31-03485-p1: "the control device retains approximately 90% of its initial PCE")
- P5-4: dual-action modifier -[supports, hypothesis]-> 400 h of maximum power point (MPP) tracking  ( primary/sec5-molecules-31-03485-p2: "retaining over 95% of their initial efficiency after 400 h")

## Q6 两篇共用的电子传输材料 PCBM 如何连到效率指标（跨篇路径）？

```json
{"path": ["PCBM", "PCE"]}
```

- P1-1: ADT-modified inverted devices -[has_value]-> power conversion efficiency  (23.9% primary/abs-p1: "achieve a power conversion efficiency of 23.9%")
- P4-6: ADT-modified inverted devices -[uses]-> PCBM  ( primary/sec2dot4-molecules-31-03485-p1: "PCBM and BCP function as the electron transport layer (ETL)")

## Q7 ADT 的两跳邻域（它改/降了哪些性质与指标）？

```json
{"entity": "ADT", "hops": 2}
```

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

## Q8 文中与 stability 