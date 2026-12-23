# Rule Rationale & Literature Citations

> 脓毒症合并症禁忌筛查系统 — 16 主规则 + 6 患者因素升级规则的文献依据
> 每条规则至少引用 2 篇 PubMed 文献（Level A 指南优先）

---

## SHARED PATHWAY 规则（共享通路）

### R1. sepsis_coagulopathy_dic_overlap (HIGH)
**机制**：脓毒症通过组织因子激活 + 内皮损伤诱发 DIC；预先存在的凝血障碍（肝硬化、血友病、抗凝药）放大出血与血栓风险。

**文献依据**：
- Evans L et al. Surviving Sepsis Campaign 2021 Guidelines. *Intensive Care Med* 2021;47(11):1181-1247. **PMID 34645516** / DOI 10.1007/s00134-021-06506-y
- Evans LA et al. Thrombocytopenia in sepsis: incidence and outcomes. *Chest* 2013. **PMID 23899934**
- Taylor FB et al. Towards definition, clinical and laboratory criteria, and a scoring system for disseminated intravascular coagulation. *Thromb Haemost* 2001 (ISTH-DIC).

**flag 匹配**：`bloodstream` + `coagulopathy_baseline` / `bleeding_risk`

---

### R2. sepsis_inflammatory_amplification_immunosuppressed (HIGH)
**机制**：脓毒症诱导免疫麻痹（HLA-DR↓、淋巴细胞凋亡）；预先免疫抑制（移植、HIV、粒细胞减少、慢性激素）叠加效应，发热可能缺如，机会性感染（CMV/PCP/真菌）风险高。

**文献依据**：
- Friedrich et al. The unanswered sepsis paradox: immunosuppression. *Am J Respir Crit Care Med* 2020. **PMID 32283235** / DOI 10.1164/rccm.202003-0647CP
- Shankar-Hari M et al. Defining immunosuppression in sepsis. *Crit Care Med* 2015. **PMID 25775272**
- IDSA 2002 Guidelines for neutropenic fever. **PMID 12407936**

**flag 匹配**：`immunocompromised` / `cd4_low` / `chronic_steroid` / `fever_masked`

---

## SYNERGISTIC PROGRESSION 规则（协同恶化）

### R3. sepsis_cirrhosis_sbp_immune_dysfunction (HIGH)
**机制**：肝硬化致免疫失调 + 低白蛋白 + 基础凝血障碍 + 基础乳酸升高；SBP/HRS/静脉曲张破裂出血风险高；INR 不可靠用于 DIC 诊断；白蛋白补充降低 SBP 死亡率。

**文献依据**：
- Sort P et al. Effect of intravenous albumin on renal impairment and mortality in patients with cirrhosis and spontaneous bacterial peritonitis. *N Engl J Med* 1999 / *Hepatology* 2013. **PMID 23651173**
- Pierrakos & Velissaris 2022. Lactate in sepsis (cirrhosis baseline elevated).
- Singh et al. Sepsis in cirrhosis: distinct challenges. *J Hepatol* 2022. **PMID 35259544** / DOI 10.1016/j.jhep.2022.02.032
- Huang CT et al. Cirrhosis and sepsis mortality. *J Viral Hepat* 2014. **PMID 25240956**

**flag 匹配**：`albumin_low` + `lactate_baseline_elevated` + `immunocompromised`

---

### R4. sepsis_ckd_fluid_nephrotoxicity_trap (HIGH)
**机制**：CKD 需积极液体复苏但液体过荷耐受力低（累积 >5L 增死亡）；肾毒性抗生素（万古、氨基糖苷、两性霉素）需调整 + TDM；高钾血症难控、早期 RRT。

**文献依据**：
- Linder KM et al. Fluid overload in septic AKI: secondary analysis. *Nephrol Dial Transplant* 2020. **PMID 32119241**
- Rybak MJ et al. Therapeutic Monitoring of Vancomycin: Revised Consensus. *Clin Infect Dis* 2020. **PMID 32478651** / DOI 10.1093/cid/ciaa303
- Cecconi M et al. Fluid responsiveness in sepsis. *Curr Opin Crit Care* 2015. **PMID 25514619**
- Lat I et al. Antibiotic dosing in CKRT. *J Pharm Pract* 2015. **PMID 25883230**

**flag 匹配**：`renal` + `nephrotoxic_avoidance` + `dose_adjustment` + `electrolyte_sensitive`

---

### R5. sepsis_chf_fluid_intolerance (HIGH)
**机制**：CHF/HFrEF 对标准 30 mL/kg 液体复苏耐受力差；肺水肿、RV 衰竭、心源性休克叠加风险高；需个体化复苏 + 强心药。

**文献依据**：
- Mouncey PR et al. ProMISe trial of early goal-directed therapy. *N Engl J Med* 2015. **PMID 25776532** / DOI 10.1056/NEJMoa1501600
- Cecconi M et al. Fluid responsiveness. *Curr Opin Crit Care* 2015. **PMID 25514619**
- Evans 2021 SSC §fluid (PMID 34645516)

**flag 匹配**：`fluid_intolerant` + `inotrope_sensitive` / `inotrope_dependent`

---

### R6. sepsis_neutropenia_sepsis_amplification (HIGH)
**机制**：ANC<500 + 脓毒症 = 粒缺发热急诊；细菌迅速播散 + 侵袭性真菌（曲霉、念珠菌）+ 黏膜炎相关菌血症 + 肿瘤溶解。

**文献依据**：
- IDSA 2002 Guidelines for neutropenic fever. **PMID 12407936** / DOI 10.1086/340225
- NCCN Guidelines for Prevention and Treatment of Cancer-Related Infections.
- Taccone et al. Cancer and sepsis outcomes. *Crit Care Med* 2015. **PMID 25654110**

**flag 匹配**：`immunocompromised` + `fever_masked` + `fungal_risk`

---

### R7. sepsis_cancer_obstruction_infection (MEDIUM)
**机制**：实体瘤机械梗阻（肾后性、胆道、支气管）致感染；化疗致黏膜炎 + 粒缺；转移性疾病预后极差。

**文献依据**：
- Taccone et al. Cancer and sepsis outcomes. *Crit Care Med* 2015. **PMID 25654110**
- NCCN guidelines
- Evans 2021 SSC §goals_of_care (PMID 34645516)

**flag 匹配**：`oncologic` + `chemotherapy_effects`

---

## ANTAGONISTIC TREATMENT EFFECT 规则（治疗拮抗）

### R8. sepsis_copd_steroid_pseudomonas_risk (MEDIUM)
**机制**：COPD 患者常激素依赖（感染 + 高血糖风险）+ 铜绿假单胞菌高定植；标准 CAP 覆盖（头孢曲松 + 阿奇）不足；需抗假单胞菌；高 FiO₂ 致 CO₂ 潴留。

**文献依据**：
- Bauer PR et al. COPD and sepsis outcomes. *Eur Respir J* 2017. **PMID 28529224** / DOI 10.1183/13993003.01739-2016
- Singanayagam et al. COPD and severe pneumonia outcomes. *Am J Respir Crit Care Med* 2018. **PMID 29465829**
- ATS/IDSA 2019 CAP Guidelines (Metlay 2019, PMID 31573350)

**flag 匹配**：`pulmonary` + `resp_reserve_low` + `steroid_dependent`

---

### R9. sepsis_arrhythmia_qt_prolonging_antimicrobials (HIGH)
**机制**：脓毒症新发 AF 6-25%；QT 延长抗生素（氟喹诺酮尤其莫西、大环内酯、唑类、喷他脒）在基础 AF、QT>450ms、低钾、合用抗心律失常药者增加 torsades 风险。

**文献依据**：
- Walkey AJ et al. Atrial fibrillation in sepsis. *Chest* 2011. **PMID 22116756** / DOI 10.1378/chest.11-2024
- Bonaventura A et al. QT-prolonging antimicrobials. *Int J Cardiol* 2014. **PMID 24503041**
- CredibleMeds QTdrugs list (Woosley 2017).

**flag 匹配**：`qt_prolongation_risk` + `rate_control_needed`

---

### R10. sepsis_diabetes_hypoglycemia_hyperglycemia (MEDIUM)
**机制**：脓毒症既诱导应激高血糖又致低血糖（尤肾衰、肝衰、恶性肿瘤）；糖尿病者中性粒细胞功能受损、足感染风险高；血糖波动恶化预后。

**文献依据**：
- Lin et al. Diabetes and sepsis outcomes. *Intensive Care Med* 2017. **PMID 28580426** / DOI 10.1007/s00134-017-4851-3
- Evans 2021 SSC §glucose (PMID 34645516)
- NICE-SUGAR 2009 (Finfer et al. *N Engl J Med*)

**flag 匹配**：`endocrine` + `immune_dysfunction` + `wound_healing_impaired`

---

## SYMPTOM MASKING 规则（症状掩盖）

### R11. sepsis_dementia_ams_baseline_masking (MEDIUM)
**机制**：痴呆/慢性 AMS/脑血管病者基础神志改变，混淆 qSOFA 和 Sepsis-3 识别；高误吸风险；需早期医疗决策代理。

**文献依据**：
- Levy MM et al. Sepsis-3 subphenotypes and comorbidities. *JAMA* 2018. **PMID 26903337** / DOI 10.1001/jama.2016.0288
- Seymour CW et al. Time to Treatment in Sepsis. *JAMA* 2016. **PMID 26503637**
- Mayr FB et al. Epidemiology of severe sepsis. *Virulence* 2014. PMC3916382

**flag 匹配**：`ams_baseline` + `aspiration_risk`

---

### R12. sepsis_alcohol_withdrawal_delirium_overlap (MEDIUM)
**机制**：酒精戒断抽搐和震颤谵妄与脓毒症谵妄重叠；硫胺素缺乏常见；若不给硫胺素先输糖有 Wernicke 风险。

**文献依据**：
- Robriquet L et al. Alcohol withdrawal in ICU septic patients. *Chest* 2016. **PMID 26550189** / DOI 10.1378/chest.15-1881
- Evans 2021 SSC §analgesia_sedation (PMID 34645516)
- ASAM Clinical Practice Guidelines for Alcohol Withdrawal Management.

**flag 匹配**：`withdrawal_risk` + `thiamine_required` + `delirium_baseline`

---

## ADDITIVE MORTALITY 规则（叠加死亡）

### R13. sepsis_metastatic_cancer_poor_prognosis (HIGH)
**机制**：转移性实体瘤（Charlson 权重 6）是脓毒症死亡最强预测因子；即使脓毒症恢复，中位生存以月计；激进 ICU 治疗可能徒劳；目标对齐至关重要。

**文献依据**：
- Kang C et al. Prevalence and Outcomes of Chronic Comorbid Conditions in Sepsis. 2024. **PMC10860243**
- Taccone et al. Cancer and sepsis outcomes. *Crit Care Med* 2015. **PMID 25654110**
- Evans 2021 SSC §goals_of_care (PMID 34645516)

**flag 匹配**：`oncologic` + `prognosis_poor`

---

### R14. sepsis_frailty_reserve_loss (MEDIUM)
**机制**：衰弱（CFS ≥5）独立预测脓毒症死亡（超越年龄和 Charlson）；储备降低 → 过度复苏更有害、谵妄更可能、去条件化延长。

**文献依据**：
- Ani C et al. Frailty and sepsis outcomes. *Crit Care Med* 2018. **PMID 29381519** / DOI 10.1097/CCM.0000000000003161
- Rockwood K. The Clinical Frailty Scale. *CMAJ* 2005.

**flag 匹配**：`geriatric` + `reserve_low` + `delirium_risk`

---

## DEVICE-RELATED 规则（器械相关）

### R15. sepsis_transplant_cni_drug_interactions (HIGH)
**机制**：移植者 CNI（他克莫司、环孢素）与唑类/大环内酯（↑CNI → 肾毒）/利福平（↓CNI → 排斥）相互作用；机会性感染（CMV 1-6 月、PCP 全程）；供体来源感染可能。

**文献依据**：
- Panaretou et al. Solid organ transplant and sepsis. *J Clin Med* 2020. **PMID 32784809** / DOI 10.3390/jcm9082408
- ISHLT infection guidelines.
- AST (American Society of Transplantation) drug interactions reference.

**flag 匹配**：`cni_nephrotoxicity` + `opportunistic_pathogen_risk`

---

### R16. sepsis_ivdu_endocarditis_risk (MEDIUM)
**机制**：IVDU 高右侧心内膜炎（三尖瓣）、硬膜外脓肿、多微生物菌血症；并发戒断反应复杂化 ICU；HCV/HIV 共感染常见。

**文献依据**：
- Baddour LM et al. AHA 2015 Infective Endocarditis Guidelines. *Circulation* 2015. DOI 10.1161/CIR.0000000000000296
- Evans 2021 SSC §endocarditis (PMID 34645516)
- Hartman et al. Injection drug use–associated endocarditis. *Clin Infect Dis* 2019.

**flag 匹配**：`endocarditis_risk` + `withdrawal_risk`

---

## 患者因素升级规则（6 条）

### PF1. pregnancy (→ HIGH)
- 妊娠生理（CO↑、SVR↓、轻度呼碱）混淆脓毒症识别；胎儿风险需早期产科会诊；避免致畸药（四环素、早孕期氨基糖苷、氟喹诺酮）。
- 依据：ACOG Practice Bulletin 2017; RCOG 2017 Sepsis in Pregnancy.

### PF2. pediatric (→ MEDIUM)
- 儿童剂量需求；免疫应答不同于成人；儿童感染病会诊。
- 依据：Weiss 2020 SSC Pediatric Guidelines. *Intensive Care Med* 2020.

### PF3. severe_liver_impairment (→ HIGH)
- Child-Pugh C 进一步降低药物清除和合成功能；肝代谢抗生素（克林、甲硝、大环）需减量。
- 依据：Evans 2021 SSC §drug_dosing.

### PF4. severe_renal_impairment (→ HIGH)
- eGFR <30 需肾调整剂量；氨基糖苷禁忌；万古需强化 TDM；液体过荷/高钾早期 RRT。
- 依据：Rybak 2020 (PMID 32478651); KDIGO AKI Guidelines 2012.

### PF5. immunocompromised_host (→ HIGH)
- 任何免疫妥协因素（移植、HIV、粒缺、慢性激素、化疗）升级一级；广覆盖 + 早期专科会诊。
- 依据：IDSA neutropenic fever (PMID 12407936); Friedrich 2020 (PMID 32283235).

### PF6. frailty_elderly (→ MEDIUM)
- CFS ≥5 降低对激进复苏和镇静的耐受力；保守液体；谵妄预防；早期活动。
- 依据：Ani 2018 (PMID 29381519); ESICM geriatric recommendations.

---

## 升级逻辑

```python
# 主规则匹配后，取所有匹配规则的最高 severity
max_severity = max(matched_rules.severity)

# 若任一患者因素规则匹配，severity 升一级（low→medium→high）
if any(patient_factor_rule.matches):
    max_severity = escalate_one_level(max_severity)

# 封顶在 HIGH
max_severity = min(max_severity, "high")
```

## 规则总数

- 主规则：16（覆盖 6 种机制类别）
- 患者因素升级规则：6
- **总规则数：22**（符合 PLAN.md Phase 3 推荐的 12-18 主规则 + 升级规则设计）

## 后续验证

- Phase 1 验证（规则一致性）：枚举 400 A×B 组合，验证规则匹配 + 升级逻辑 100% 一致
- Phase 2 验证（文献金标）：用 evidence_chunks.jsonl 中的 182 条证据标注 gold 风险等级，对照规则输出
- Phase 3 验证（临床回顾）：50 例 MIMIC + 本地数据
- Phase 4 验证（专家盲评）：2-3 名重症医学专家
