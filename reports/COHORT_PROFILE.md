# VeriGraph Phase A cohort profile

Snapshot: `verigraph-phase-a-20261215T180352Z`

Selected: **1200 works**, 1200 unique OpenAlex IDs.

Selection: 300 per stratum; 240 DOI + 60 no-DOI target per stratum when the eligible pool permits; year × type buckets allocated by square-root weighting; institution-bearing records first within buckets; deterministic SHA-256 rank thereafter; cross-stratum duplicates excluded after first selection.

The trustworthy-AI stratum had only 55 eligible no-DOI works after exclusions, so its actual mix is 245 DOI + 55 no-DOI. The other three strata meet 240 + 60 exactly.

| Stratum | Works | DOI | Institution | Authorships | Article | Conference | Preprint |
|---|---:|---:|---:|---:|---:|---:|---:|
| data_engineering_integration | 300 | 240 | 282 | 1468 | 191 | 75 | 34 |
| database_systems | 300 | 240 | 285 | 1195 | 158 | 102 | 40 |
| knowledge_graphs | 300 | 240 | 297 | 1322 | 147 | 102 | 51 |
| trustworthy_ai_agents | 300 | 245 | 285 | 1749 | 163 | 72 | 65 |

Selected works SHA-256: `988b33b393dded4ba3f5f159455f4523af1f1782fc5277c775f61cd6e694be5e`
