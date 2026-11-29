# Citation management report

Manuscript: `manuscript.md` (md, sha256 e6b34fca9030b54a). Library: `cnki.txt` (cnki, 3 records), `export.ris` (ris, 4 records), `library.bib` (bib, 14 records).

Target style: **GB/T 7714-2015 顺序编码制**. Citation points: 8; references listed: 8; inserted 4, removed 4, kept 4.

## Open items

- none

## Citation points (sentence -> record -> basis)

| point | sentence id | sentence | record | no./label | change | verdict | basis |
|-|-|-|-|-|-|-|-|
| C1 | P3#s1 | Deep learning has transformed pattern recognition over the last decade . | lecun2015deep | 1 | kept | supports | review of deep learning advances |
| C7 | P3#s2 | Convolutional networks trained on ImageNet reduced the top-5 error substantially compared with earlier methods . | krizhevsky2012 | 2 | inserted | supports | conference version reports the ImageNet top-5 error improvement over prior state of the art |
| C2 | P3#s3 | Residual connections make it possible to train networks with more than 100 layers . | he2016deep | 3 | kept | supports | abstract: residual nets up to 152 layers |
| C3 | P3#s4 | Self-attention models dispense with recurrence entirely and are now the dominant architecture for machine translation . | vaswani2017attention | 4 | kept | partially_supports | abstract: dispenses with recurrence; 'dominant architecture' is not stated in the source |
| C3 | P3#s4 | Self-attention models dispense with recurrence entirely and are now the dominant architecture for machine translation . | devlin2019bert | 6 | removed |  |  |
| C8 | P4#s1 | Recurrent networks with gating units were proposed to address vanishing gradients in long sequences . | hochreiter1997long | 5 | inserted | supports | abstract: LSTM with multiplicative gate units addresses decaying error backflow |
| C9 | P4#s2 | Pre-trained bidirectional encoders achieved state-of-the-art results on eleven language understanding benchmarks . | devlin2019bert | 6 | inserted | supports | abstract: new state-of-the-art results on eleven NLP tasks |
| C4 | P4#s3 | Adaptive moment estimation is widely used for training these models . | kingma2014 | 7 | kept | supports | abstract introduces Adam |
| C4 | P4#s3 | Adaptive moment estimation is widely used for training these models . | devlin2019bert | 6 | removed |  |  |
| C4 | P4#s3 | Adaptive moment estimation is widely used for training these models . | hochreiter1997long | 5 | removed |  |  |
| C5 | P5#s1 | Chinese surveys have reviewed seventy years of neural network research . | jiao2016 | 8 | inserted | supports | CNKI record: 神经网络七十年:回顾与展望 (survey) |
| C6 | P5#s2 | Quantum residual transformers were recently reported to outperform all classical models . | M7 |  | removed |  |  |

## Reference list (GB/T 7714-2015 顺序编码制)

- [1] LECUN Y, BENGIO Y, HINTON G. Deep learning[J]. Nature, 2015, 521(7553): 436-444. DOI:10.1038/nature14539.  `lecun2015deep`
- [2] KRIZHEVSKY A, SUTSKEVER I, HINTON G E. ImageNet classification with deep convolutional neural networks[C]//Advances in Neural Information Processing Systems 25. 2012: 1097-1105.  `krizhevsky2012`
- [3] HE K, ZHANG X, REN S, et al. Deep Residual Learning for Image Recognition[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR). 2016: 770-778. DOI:10.1109/CVPR.2016.90.  `he2016deep`
- [4] VASWANI A, SHAZEER N, PARMAR N, et al. Attention is All you Need[C]//Advances in Neural Information Processing Systems. 2017: 5998-6008.  `vaswani2017attention`
- [5] HOCHREITER S, SCHMIDHUBER J. Long Short-Term Memory[J]. Neural Computation, 1997, 9(8): 1735-1780. DOI:10.1162/neco.1997.9.8.1735.  `hochreiter1997long`
- [6] DEVLIN J, CHANG M W, LEE K, et al. BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding[C]//Proceedings of the 2019 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies. 2019: 4171-4186. DOI:10.18653/v1/N19-1423.  `devlin2019bert`
- [7] KINGMA D P, BA J. Adam: A Method for Stochastic Optimization[J/OL]. arXiv preprint arXiv:1412.6980, 2014. https://arxiv.org/abs/1412.6980.  `kingma2014`
- [8] JIAO L, YANG S, LIU F, et al. Seventy Years beyond Neural Networks: Retrospect and Prospect[J]. Chinese Journal of Computers, 2016, 39(8): 1697-1716. DOI:10.11897/SP.J.1016.2016.01697.  `jiao2016`

## Numbering (old -> new)

| record | old | new |
|-|-|-|
| lecun2015deep | 3 | 1 |
| krizhevsky2012 | - | 2 |
| he2016deep | 1 | 3 |
| vaswani2017attention | 2 | 4 |
| hochreiter1997long | 6 | 5 |
| devlin2019bert | 5 | 6 |
| kingma2014 | 4 | 7 |
| jiao2016 | - | 8 |
| M7 | 7 | removed |

## Duplicates merged

- **jiao2016** <- cnki2016: D1 same DOI 10.11897/sp.j.1016.2016.01697
- **kingma2014** <- M4: D2 same arXiv id 1412.6980
- **hochreiter1997long** <- hochreiter1997, M6: D1 same DOI 10.1162/neco.1997.9.8.1735; D4 identical normalised title + first author 'hochreiter'; D4 identical normalised title + first author 'hochreiter'
- **he2016deep** <- he2015deep, M1: D6 identical title + first author 'he'; preprint vs published version (2016 vs 2015); D4 identical normalised title + first author 'he'; D6 identical title + first author 'he'; preprint vs published version (2015 vs 2016)
- **vaswani2017attention** <- M2: D4 identical normalised title + first author 'vaswani'
- **devlin2019bert** <- devlin2018bert, M5: D6 identical title + first author 'devlin'; preprint vs published version (2019 vs 2018); D4 identical normalised title + first author 'devlin'; D6 identical title + first author 'devlin'; preprint vs published version (2018 vs 2018)
- **lecun2015deep** <- M3: D4 identical normalised title + first author 'lecun'

Kept apart / to review:

- krizhevsky2012 / krizhevsky2017imagenet: USER kept separate by agent decision
- he2016identity / M1: N1 same first author and year, different works (title similarity 0.40)

## Metadata corrections

- devlin2019bert.year: '2018' -> '2019' (manuscript list entry M5 differs from library record; library value used)

## Outputs

- `change_log.json` all changes
- `citation_map.csv` every citation point: sentence, record, number, old marker, change, verdict, basis
- `citation_map.jsonl` every citation point: sentence, record, number, old marker, change, verdict, basis
- `dedup_report.json` merged groups, rules and evidence
- `library_dedup.bib` deduplicated library
- `manuscript_revised.docx` revised manuscript
- `manuscript_revised.md` revised manuscript
- `numbering_map.json` old -> new numbers
- `quality.json` checks
- `references.bib` reference list / exports
- `references.csl.json` reference list / exports
- `references.ris` reference list / exports
- `references_gbt7714-numeric.txt` reference list / exports
- `result.json` 
