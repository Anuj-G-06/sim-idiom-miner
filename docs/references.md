# References

Every entry below was resolved against **Crossref** (DOI) or the **arXiv API** on
2026-09-26 and checked by string-matching the returned title against the title we
expected. Nothing here is typed from memory. `Venue (ours)` is how
[`01-literature.md`](01-literature.md) labels the paper; where the authoritative record
disagrees or is silent, the **note** column says so.

Regenerate with `scratchpad/build_refs.py`; BibTeX for all of these is in
[`references.bib`](references.bib) (UTF-8 — use `biblatex`, or `\usepackage[utf8]{inputenc}`).


## Tier 0 — read this week

| Paper | Authors | Date | Venue (ours) | Locator | Note |
|---|---|---|---|---|---|
| **Potential usage of Java language features** | Dyer, Rajan, Nguyen & Nguyen | 2014 | ICSE 2014 | `doi:10.1145/2568225.2568295` |  |
| **Promises and perils of mining GitHub** | Kalliamvakou et al. (6 authors) | 2014 | MSR 2014 | `doi:10.1145/2597073.2597074` |  |
| **reaper — Curating GitHub (the preprint we read)** | Munaiah, Kroh, Cabrey & Nagappan | 2016 | PeerJ preprint 2016 | `doi:10.7287/peerj.preprints.2617v1` | every reaper figure in our notes comes from this text |
| **reaper — Curating GitHub (published version)** | Munaiah, Kroh, Cabrey & Nagappan | 2017 | EMSE 2017 | `doi:10.1007/s10664-017-9512-6` | paywalled; we did not read it. Cite for the paper, not for our quoted numbers |
| **DejaVu — map of code duplicates** | Lopes et al. (8 authors) | 2017 | OOPSLA 2017 | `doi:10.1145/3133908` |  |
| **Adverse effects of code duplication** | Allamanis | 2019 | Onward! 2019 | `doi:10.1145/3359591.3359735` |  |
| **Escaping the Time Pit** | Flint, Chauhan & Dyer | 2021 | MSR 2021 | `doi:10.1109/msr52588.2021.00022` |  |

## Tier 1 — while stage 3 is drafted

| Paper | Authors | Date | Venue (ours) | Locator | Note |
|---|---|---|---|---|---|
| **Impact of tangled code changes** | Herzig & Zeller | 2013 | MSR 2013 | `doi:10.1109/msr.2013.6624018` |  |
| **LHDiff** | Asaduzzaman, Roy, Schneider & Penta | 2013 | ICSM 2013 | `doi:10.1109/icsm.2013.34` |  |
| **Python 2 to 3 transition** | Malloy & Power | 2018 | EMSE 2018 | `doi:10.1007/s10664-018-9637-2` | the closest Python analogue to Dyer ICSE 2014 |
| **CodeShovel** | Grund et al. (5 authors) | 2021 | ICSE 2021 | `doi:10.1109/icse43902.2021.00135` |  |
| **RIdiom — Making Python code idiomatic** | Zhang et al. (5 authors) | 2022 | ESEC/FSE 2022 | `doi:10.1145/3540250.3549143` |  |
| **Configuration issues in PyPI** | Peng et al. (6 authors) | 2024 | ICSE 2024 | `doi:10.1145/3597503.3639077` |  |
| **Perplexity for LLM-code detection** | Xu et al. (11 authors) | 2024 | TOSEM | `doi:10.1145/3748506` | acceptance confirmed in the preprint |
| **Mining coding agent activity** | Robbes et al. (5 authors) | 2026 | MSR 2026 | `arXiv:2601.18345v1` | acceptance confirmed in the preprint |
| **AIDev** | Li, Zhang & Hassan | 2026 | MSR 2026 | `doi:10.1145/3793302.3797249` | confirmed — ACM proceedings DOI |

## Tier 2 — reference

| Paper | Authors | Date | Venue (ours) | Locator | Note |
|---|---|---|---|---|---|
| **Programming languages and code quality (top-50-by-stars)** | Ray, Posnett, Filkov & Devanbu | 2014 | FSE 2014 | `doi:10.1145/2635868.2635922` | the origin of star-ranked selection; reaper benchmarked against its scheme |
| **Quantifying the Python 2->3 transition** | Malloy & Power | 2017 | ESEM 2017 | `doi:10.1109/esem.2017.45` | the conference version of malloy2018 |
| **What's in a GitHub Star?** | Borges & Tulio Valente | 2018 | JSS 2018 | `doi:10.1016/j.jss.2018.09.016` | what starring MEANS; not a quality evaluation |
| **World of Code** | Ma et al. (5 authors) | 2019 | MSR 2019 | `doi:10.1109/msr.2019.00031` |  |
| **Real-world labelling** | Jimenez et al. (6 authors) | 2019 | ESEC/FSE 2019 | `doi:10.1145/3338906.3338941` |  |
| **Bug-fixing patches in the wild** | Tufano et al. (6 authors) | 2019 | TOSEM 2019 | `doi:10.1145/3340544` |  |
| **Reproduction of Ray et al.** | Berger et al. (5 authors) | 2019 | TOPLAS 2019 | `doi:10.1145/3340571` | reduces the original 11 language associations to 4; read with ray2014, never alone |
| **PHANTOM** | Pickerill et al. (5 authors) | 2020 | EMSE 2020 | `doi:10.1007/s10664-020-09825-8` |  |
| **Preserving order of data** | Falessi et al. (5 authors) | 2020 | EMSE 2020 | `doi:10.1007/s10664-020-09868-x` |  |
| **SEART GHS — Sampling projects in GitHub** | Dabic, Aghajani & Bavota | 2021 | MSR 2021 | `doi:10.1109/msr52588.2021.00074` |  |
| **PyRef** | Atwi et al. (8 authors) | 2021 | SCAM 2021 | `doi:10.1109/scam52516.2021.00025` | first lookup hit a Morressier abstract; this is the IEEE paper |
| **Evaluation methodologies for code summarization** | Nie et al. (5 authors) | 2022 | ACL 2022 | `doi:10.18653/v1/2022.acl-long.339` |  |
| **Repetitive code changes in Python ML** | Dilhara, Ketkar, Sannidhi & Dig | 2022 | ICSE 2022 | `doi:10.1145/3510003.3510225` |  |
| **SWE-bench** | Jimenez et al. (7 authors) | 2023 | ICLR 2024 | `arXiv:2310.06770v3` | ICLR 2024 stated on the preprint |
| **SWE-Bench+** | Aleithan et al. (6 authors) | 2024 | arXiv 2024 | `arXiv:2410.06992v2` | arXiv only |

## Not now

| Paper | Authors | Date | Venue (ours) | Locator | Note |
|---|---|---|---|---|---|
| **Boa** | Dyer, Nguyen, Rajan & Nguyen | 2013 | ICSE 2013 | `doi:10.1109/icse.2013.6606588` | SourceForge only; service down |
| **GHTorrent** | Gousios | 2013 | MSR 2013 | `doi:10.1109/msr.2013.6624034` | service gone |
| **Diversity in SE research** | Nagappan, Zimmermann & Bird | 2013 | ESEC/FSE 2013 | `doi:10.1145/2491411.2491415` | artifacts gone; first lookup hit a later book chapter |
| **RefDiff** | Silva & Valente | 2017 | MSR 2017 | `doi:10.1109/msr.2017.14` | no Python |
| **RefactoringMiner** | Tsantalis et al. (5 authors) | 2018 | ICSE 2018 | `doi:10.1145/3180155.3180206` | Java only |
| **RefDiff 2.0** | Silva et al. (5 authors) | 2021 | TSE 2021 | `doi:10.1109/tse.2020.2968072` | no Python |
| **RefactoringMiner 2.0** | Tsantalis, Ketkar & Dig | 2022 | TSE 2022 | `doi:10.1109/tse.2020.3007722` | Java only |
| **The Stack** | Kocetkov et al. (13 authors) | 2022 | TMLR 2023 | `arXiv:2211.15533v1` | venue from our notes; not stated on the preprint |
| **StarCoder** | Li et al. (67 authors) | 2023 | TMLR 2023 | `arXiv:2305.06161v2` | venue from our notes; not stated on the preprint |

## Cited in stage 1, not on the reading list

| Paper | Authors | Date | Venue (ours) | Locator | Note |
|---|---|---|---|---|---|
| **SZZ — When do changes induce fixes?** | Śliwerski, Zimmermann & Zeller | 2005 | MSR 2005 | `doi:10.1145/1083142.1083147` |  |
| **Promises and perils of mining git** | Bird et al. (6 authors) | 2009 | MSR 2009 | `doi:10.1109/msr.2009.5069475` |  |
| **Defects4J** | Just, Jalali & Ernst | 2014 | ISSTA 2014 | `doi:10.1145/2610384.2628055` |  |
| **License usage and changes** | Vendome et al. (6 authors) | 2016 | EMSE 2017 | `doi:10.1007/s10664-016-9438-4` | Crossref dates it 2016 (online first); our notes say 2017 |
| **Refactoring's impact on SZZ** | Neto, da Costa & Kulesza | 2018 | SANER 2018 | `doi:10.1109/saner.2018.8330225` |  |
| **Fix-inducing changes a moving target?** | McIntosh & Kamei | 2018 | TSE 2018 | `doi:10.1109/tse.2017.2693980` |  |
| **cregit** | German, Adams & Stewart | 2019 | EMSE 2019 | `doi:10.1007/s10664-019-09704-x` |  |
| **BugsInPy** | Widyasari et al. (16 authors) | 2020 | ESEC/FSE 2020 | `doi:10.1145/3368089.3417943` |  |
| **BIMAN — bots that commit code** | Dey et al. (7 authors) | 2020 | MSR 2020 | `doi:10.1145/3379597.3387478` |  |
| **Ethics in mining software repositories** | Gold & Krinke | 2021 | EMSE 2022 | `doi:10.1007/s10664-021-10057-7` |  |
| **Developer-informed SZZ oracle** | Rosa et al. (7 authors) | 2021 | ICSE 2021 | `doi:10.1109/icse43902.2021.00049` |  |
| **BoDeGHa — bot detection** | Golzadeh, Decan, Legay & Mens | 2021 | JSS 2021 | `doi:10.1016/j.jss.2021.110911` |  |
| **Sampling in SE research** | Baltes & Ralph | 2022 | EMSE 2022 | `doi:10.1007/s10664-021-10072-8` |  |
| **PyMigBench** | Islam, Jha, Nadi & Akhmetov | 2023 | MSR 2023 | `doi:10.1109/msr59073.2023.00075` | our stage-1 doc says FSE 2024 — the verified record is MSR 2023 |
| **LiveCodeBench** | Jain et al. (10 authors) | 2024 | ICLR 2025 | `arXiv:2403.07974v2` | venue from our notes; not stated on the preprint |
| **Quantifying contamination** | Riddell, Ni & Cohan | 2024 | ACL 2024 | `doi:10.18653/v1/2024.acl-long.761` |  |
| **Traces of memorisation** | Al-Kaswan, Izadi & van Deursen | 2024 | ICSE 2024 | `doi:10.1145/3597503.3639133` |  |
| **DetectCodeGPT — Between lines of code** | Shi, Zhang, Wan & Gu | 2024 | ICSE 2025 | `arXiv:2401.06461v5` | acceptance confirmed in the preprint |
| **How far are we? (AI-code detection)** | Suh et al. (5 authors) | 2025 | ICSE 2025 | `doi:10.1109/icse55347.2025.00064` | first lookup hit a Qeios posting; this is the IEEE paper |
| **Echoes of AI** | Borg et al. (8 authors) | 2025 | EMSE 2026 | `arXiv:2507.00788v3` | CONFLICT: the preprint says registered report with in-principle acceptance at ICSME 2025 |

---

## Full citations


**Tier 0 — read this week**

- `[dyer2014]` Dyer, Robert, Rajan, Hridesh, Nguyen, Hoan Anh & Nguyen, Tien N. 2014. Mining billions of AST nodes to study actual and potential usage of Java language features. Proceedings of the 36th International Conference on Software Engineering, pp. 779-790. https://doi.org/10.1145/2568225.2568295
- `[kalliamvakou2014]` Kalliamvakou, Eirini, Gousios, Georgios, Blincoe, Kelly, Singer, Leif, German, Daniel M. & Damian, Daniela. 2014. The promises and perils of mining GitHub. Proceedings of the 11th Working Conference on Mining Software Repositories, pp. 92-101. https://doi.org/10.1145/2597073.2597074
- `[munaiah2017]` Munaiah, Nuthan, Kroh, Steven, Cabrey, Craig & Nagappan, Meiyappan. 2016. Curating GitHub for engineered software projects. PeerJ preprint 2016. https://doi.org/10.7287/peerj.preprints.2617v1
- `[munaiah2017emse]` Munaiah, Nuthan, Kroh, Steven, Cabrey, Craig & Nagappan, Meiyappan. 2017. Curating GitHub for engineered software projects. Empirical Software Engineering 22, pp. 3219-3253. https://doi.org/10.1007/s10664-017-9512-6
- `[lopes2017]` Lopes, Cristina V., Maj, Petr, Martins, Pedro, Saini, Vaibhav, Yang, Di, Zitny, Jakub, Sajnani, Hitesh & Vitek, Jan. 2017. DéjàVu: a map of code duplicates on GitHub. Proceedings of the ACM on Programming Languages 1, pp. 1-28. https://doi.org/10.1145/3133908
- `[allamanis2019]` Allamanis, Miltiadis. 2019. The adverse effects of code duplication in machine learning models of code. Proceedings of the 2019 ACM SIGPLAN International Symposium on New Ideas, New Paradigms, and Reflections on Programming and Software, pp. 143-153. https://doi.org/10.1145/3359591.3359735
- `[flint2021]` Flint, Samuel W., Chauhan, Jigyasa & Dyer, Robert. 2021. Escaping the Time Pit: Pitfalls and Guidelines for Using Time-Based Git Data. 2021 IEEE/ACM 18th International Conference on Mining Software Repositories (MSR), pp. 85-96. https://doi.org/10.1109/msr52588.2021.00022

**Tier 1 — while stage 3 is drafted**

- `[herzig2013]` Herzig, Kim & Zeller, Andreas. 2013. The impact of tangled code changes. 2013 10th Working Conference on Mining Software Repositories (MSR), pp. 121-130. https://doi.org/10.1109/msr.2013.6624018
- `[asaduzzaman2013]` Asaduzzaman, Muhammad, Roy, Chanchal K., Schneider, Kevin A. & Penta, Massimiliano Di. 2013. LHDiff: A Language-Independent Hybrid Approach for Tracking Source Code Lines. 2013 IEEE International Conference on Software Maintenance, pp. 230-239. https://doi.org/10.1109/icsm.2013.34
- `[malloy2018]` Malloy, Brian A. & Power, James F. 2018. An empirical analysis of the transition from Python 2 to Python 3. Empirical Software Engineering 24, pp. 751-778. https://doi.org/10.1007/s10664-018-9637-2
- `[grund2021]` Grund, Felix, Chowdhury, Shaiful Alam, Bradley, Nick C., Hall, Braxton & Holmes, Reid. 2021. CodeShovel: Constructing Method-Level Source Code Histories. 2021 IEEE/ACM 43rd International Conference on Software Engineering (ICSE), pp. 1510-1522. https://doi.org/10.1109/icse43902.2021.00135
- `[zhang2022ridiom]` Zhang, Zejun, Xing, Zhenchang, Xia, Xin, Xu, Xiwei & Zhu, Liming. 2022. Making Python code idiomatic by automatic refactoring non-idiomatic Python code with pythonic idioms. Proceedings of the 30th ACM Joint European Software Engineering Conference and Symposium on the Foundations of Software Engineering, pp. 696-708. https://doi.org/10.1145/3540250.3549143
- `[peng2024]` Peng, Yun, Hu, Ruida, Wang, Ruoke, Gao, Cuiyun, Li, Shuqing & Lyu, Michael R. 2024. Less is More? An Empirical Study on Configuration Issues in Python PyPI Ecosystem. Proceedings of the IEEE/ACM 46th International Conference on Software Engineering, pp. 1-12. https://doi.org/10.1145/3597503.3639077
- `[xu2025perplexity]` Xu, Jinwei, Zhang, He, Yang, Yanjing, Yang, Lanxin, Cheng, Zeru, Lyu, Jun, Liu, Bohan, Zhou, Xin, Bacchelli, Alberto, Chiam, Yin Kia & Chiew, Thiam Kian. 2024. One Size Does Not Fit All: Investigating Efficacy of Perplexity in Detecting LLM-Generated Code. arXiv:2412.16525v2 [TOSEM].
- `[robbes2026]` Robbes, Romain, Matricon, Théo, Degueule, Thomas, Hora, Andre & Zacchiroli, Stefano. 2026. Promises, Perils, and (Timely) Heuristics for Mining Coding Agent Activity. arXiv:2601.18345v1 [MSR 2026].
- `[li2026aidev]` Li, Hao, Zhang, Haoxiang & Hassan, Ahmed E. 2026. AIDev: Studying AI Coding Agents on GitHub. Proceedings of the 23rd International Conference on Mining Software Repositories, pp. 1029-1033. https://doi.org/10.1145/3793302.3797249

**Tier 2 — reference**

- `[ray2014]` Ray, Baishakhi, Posnett, Daryl, Filkov, Vladimir & Devanbu, Premkumar. 2014. A large scale study of programming languages and code quality in github. Proceedings of the 22nd ACM SIGSOFT International Symposium on Foundations of Software Engineering, pp. 155-165. https://doi.org/10.1145/2635868.2635922
- `[malloy2017]` Malloy, Brian A. & Power, James F. 2017. Quantifying the Transition from Python 2 to 3: An Empirical Study of Python Applications. 2017 ACM/IEEE International Symposium on Empirical Software Engineering and Measurement (ESEM), pp. 314-323. https://doi.org/10.1109/esem.2017.45
- `[borges2018]` Borges, Hudson & Tulio Valente, Marco. 2018. What’s in a GitHub Star? Understanding Repository Starring Practices in a Social Coding Platform. Journal of Systems and Software 146, pp. 112-129. https://doi.org/10.1016/j.jss.2018.09.016
- `[ma2019woc]` Ma, Yuxing, Bogart, Chris, Amreen, Sadika, Zaretzki, Russell & Mockus, Audris. 2019. World of Code: An Infrastructure for Mining the Universe of Open Source VCS Data. 2019 IEEE/ACM 16th International Conference on Mining Software Repositories (MSR), pp. 143-154. https://doi.org/10.1109/msr.2019.00031
- `[jimenez2019]` Jimenez, Matthieu, Rwemalika, Renaud, Papadakis, Mike, Sarro, Federica, Le Traon, Yves & Harman, Mark. 2019. The importance of accounting for real-world labelling when predicting software vulnerabilities. Proceedings of the 2019 27th ACM Joint Meeting on European Software Engineering Conference and Symposium on the Foundations of Software Engineering, pp. 695-705. https://doi.org/10.1145/3338906.3338941
- `[tufano2019]` Tufano, Michele, Watson, Cody, Bavota, Gabriele, Penta, Massimiliano Di, White, Martin & Poshyvanyk, Denys. 2019. An Empirical Study on Learning Bug-Fixing Patches in the Wild via Neural Machine Translation. ACM Transactions on Software Engineering and Methodology 28, pp. 1-29. https://doi.org/10.1145/3340544
- `[berger2019]` Berger, Emery D., Hollenbeck, Celeste, Maj, Petr, Vitek, Olga & Vitek, Jan. 2019. On the Impact of Programming Languages on Code Quality. ACM Transactions on Programming Languages and Systems 41, pp. 1-24. https://doi.org/10.1145/3340571
- `[pickerill2020]` Pickerill, Peter, Jungen, Heiko Joshua, Ochodek, Mirosław, Maćkowiak, Michał & Staron, Miroslaw. 2020. PHANTOM: Curating GitHub for engineered software projects using time-series clustering. Empirical Software Engineering 25, pp. 2897-2929. https://doi.org/10.1007/s10664-020-09825-8
- `[falessi2020]` Falessi, Davide, Huang, Jacky, Narayana, Likhita, Thai, Jennifer Fong & Turhan, Burak. 2020. On the need of preserving order of data when validating within-project defect classifiers. Empirical Software Engineering 25, pp. 4805-4830. https://doi.org/10.1007/s10664-020-09868-x
- `[dabic2021]` Dabic, Ozren, Aghajani, Emad & Bavota, Gabriele. 2021. Sampling Projects in GitHub for MSR Studies. 2021 IEEE/ACM 18th International Conference on Mining Software Repositories (MSR), pp. 560-564. https://doi.org/10.1109/msr52588.2021.00074
- `[atwi2021pyref]` Atwi, Hassan, Lin, Bin, Tsantalis, Nikolaos, Kashiwa, Yutaro, Kamei, Yasutaka, Ubayashi, Naoyasu, Bavota, Gabriele & Lanza, Michele. 2021. PYREF: Refactoring Detection in Python Projects. 2021 IEEE 21st International Working Conference on Source Code Analysis and Manipulation (SCAM), pp. 136-141. https://doi.org/10.1109/scam52516.2021.00025
- `[nie2022]` Nie, Pengyu, Zhang, Jiyang, Li, Junyi Jessy, Mooney, Ray & Gligoric, Milos. 2022. Impact of Evaluation Methodologies on Code Summarization. Proceedings of the 60th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), pp. 4936-4960. https://doi.org/10.18653/v1/2022.acl-long.339
- `[dilhara2022]` Dilhara, Malinda, Ketkar, Ameya, Sannidhi, Nikhith & Dig, Danny. 2022. Discovering repetitive code changes in python ML systems. Proceedings of the 44th International Conference on Software Engineering, pp. 736-748. https://doi.org/10.1145/3510003.3510225
- `[jimenez2024swe]` Jimenez, Carlos E., Yang, John, Wettig, Alexander, Yao, Shunyu, Pei, Kexin, Press, Ofir & Narasimhan, Karthik. 2023. SWE-bench: Can Language Models Resolve Real-World GitHub Issues?. arXiv:2310.06770v3 [ICLR 2024].
- `[aleithan2024]` Aleithan, Reem, Xue, Haoran, Mohajer, Mohammad Mahdi, Nnorom, Elijah, Uddin, Gias & Wang, Song. 2024. SWE-Bench+: Enhanced Coding Benchmark for LLMs. arXiv:2410.06992v2 [arXiv 2024].

**Not now**

- `[dyer2013boa]` Dyer, Robert, Nguyen, Hoan Anh, Rajan, Hridesh & Nguyen, Tien N. 2013. Boa: A language and infrastructure for analyzing ultra-large-scale software repositories. 2013 35th International Conference on Software Engineering (ICSE), pp. 422-431. https://doi.org/10.1109/icse.2013.6606588
- `[gousios2013]` Gousios, Georgios. 2013. The GHTorent dataset and tool suite. 2013 10th Working Conference on Mining Software Repositories (MSR), pp. 233-236. https://doi.org/10.1109/msr.2013.6624034
- `[nagappan2013]` Nagappan, Meiyappan, Zimmermann, Thomas & Bird, Christian. 2013. Diversity in software engineering research. Proceedings of the 2013 9th Joint Meeting on Foundations of Software Engineering, pp. 466-476. https://doi.org/10.1145/2491411.2491415
- `[silva2017refdiff]` Silva, Danilo & Valente, Marco Tulio. 2017. RefDiff: Detecting Refactorings in Version Histories. 2017 IEEE/ACM 14th International Conference on Mining Software Repositories (MSR), pp. 269-279. https://doi.org/10.1109/msr.2017.14
- `[tsantalis2018]` Tsantalis, Nikolaos, Mansouri, Matin, Eshkevari, Laleh M., Mazinanian, Davood & Dig, Danny. 2018. Accurate and efficient refactoring detection in commit history. Proceedings of the 40th International Conference on Software Engineering, pp. 483-494. https://doi.org/10.1145/3180155.3180206
- `[silva2021refdiff2]` Silva, Danilo, da Silva, Joao Paulo, Santos, Gustavo, Terra, Ricardo & Valente, Marco Tulio. 2021. RefDiff 2.0: A Multi-Language Refactoring Detection Tool. IEEE Transactions on Software Engineering 47, pp. 2786-2802. https://doi.org/10.1109/tse.2020.2968072
- `[tsantalis2022]` Tsantalis, Nikolaos, Ketkar, Ameya & Dig, Danny. 2022. RefactoringMiner 2.0. IEEE Transactions on Software Engineering 48, pp. 930-950. https://doi.org/10.1109/tse.2020.3007722
- `[kocetkov2023stack]` Kocetkov, Denis, Li, Raymond, Allal, Loubna Ben, Li, Jia, Mou, Chenghao, Ferrandis, Carlos Muñoz, Jernite, Yacine, Mitchell, Margaret, Hughes, Sean, Wolf, Thomas, Bahdanau, Dzmitry, Werra, Leandro von & Vries, Harm de. 2022. The Stack: 3 TB of permissively licensed source code. arXiv:2211.15533v1 [TMLR 2023].
- `[li2023starcoder]` Li, Raymond, Allal, Loubna Ben, Zi, Yangtian, Muennighoff, Niklas, Kocetkov, Denis, Mou, Chenghao, Marone, Marc, Akiki, Christopher, Li, Jia, Chim, Jenny, Liu, Qian, Zheltonozhskii, Evgenii, Zhuo, Terry Yue, Wang, Thomas, Dehaene, Olivier, Davaadorj, Mishig, Lamy-Poirier, Joel, Monteiro, João, Shliazhko, Oleh, Gontier, Nicolas, Meade, Nicholas, Zebaze, Armel, Yee, Ming-Ho, Umapathi, Logesh Kumar, Zhu, Jian, Lipkin, Benjamin, Oblokulov, Muhtasham, Wang, Zhiruo, Murthy, Rudra, Stillerman, Jason, Patel, Siva Sankalp, Abulkhanov, Dmitry, Zocca, Marco, Dey, Manan, Zhang, Zhihan, Fahmy, Nour, Bhattacharyya, Urvashi, Yu, Wenhao, Singh, Swayam, Luccioni, Sasha, Villegas, Paulo, Kunakov, Maxim, Zhdanov, Fedor, Romero, Manuel, Lee, Tony, Timor, Nadav, Ding, Jennifer, Schlesinger, Claire, Schoelkopf, Hailey, Ebert, Jan, Dao, Tri, Mishra, Mayank, Gu, Alex, Robinson, Jennifer, Anderson, Carolyn Jane, Dolan-Gavitt, Brendan, Contractor, Danish, Reddy, Siva, Fried, Daniel, Bahdanau, Dzmitry, Jernite, Yacine, Ferrandis, Carlos Muñoz, Hughes, Sean, Wolf, Thomas, Guha, Arjun, Werra, Leandro von & Vries, Harm de. 2023. StarCoder: may the source be with you!. arXiv:2305.06161v2 [TMLR 2023].

**Cited in stage 1, not on the reading list**

- `[sliwerski2005szz]` Śliwerski, Jacek, Zimmermann, Thomas & Zeller, Andreas. 2005. When do changes induce fixes?. Proceedings of the 2005 international workshop on Mining software repositories  - MSR '05, pp. 1-5. https://doi.org/10.1145/1083142.1083147
- `[bird2009]` Bird, Christian, Rigby, Peter C., Barr, Earl T., Hamilton, David J., German, Daniel M. & Devanbu, Prem. 2009. The promises and perils of mining git. 2009 6th IEEE International Working Conference on Mining Software Repositories, pp. 1-10. https://doi.org/10.1109/msr.2009.5069475
- `[just2014d4j]` Just, René, Jalali, Darioush & Ernst, Michael D. 2014. Defects4J: a database of existing faults to enable controlled testing studies for Java programs. Proceedings of the 2014 International Symposium on Software Testing and Analysis, pp. 437-440. https://doi.org/10.1145/2610384.2628055
- `[vendome2017]` Vendome, Christopher, Bavota, Gabriele, Penta, Massimiliano Di, Linares-Vásquez, Mario, German, Daniel & Poshyvanyk, Denys. 2016. License usage and changes: a large-scale study on gitHub. Empirical Software Engineering 22, pp. 1537-1577. https://doi.org/10.1007/s10664-016-9438-4
- `[neto2018]` Neto, Edmilson Campos, da Costa, Daniel Alencar & Kulesza, Uira. 2018. The impact of refactoring changes on the SZZ algorithm: An empirical study. 2018 IEEE 25th International Conference on Software Analysis, Evolution and Reengineering (SANER), pp. 380-390. https://doi.org/10.1109/saner.2018.8330225
- `[mcintosh2018]` McIntosh, Shane & Kamei, Yasutaka. 2018. Are Fix-Inducing Changes a Moving Target? A Longitudinal Case Study of Just-In-Time Defect Prediction. IEEE Transactions on Software Engineering 44, pp. 412-428. https://doi.org/10.1109/tse.2017.2693980
- `[german2019cregit]` German, Daniel M., Adams, Bram & Stewart, Kate. 2019. cregit: Token-level blame information in git version control repositories. Empirical Software Engineering 24, pp. 2725-2763. https://doi.org/10.1007/s10664-019-09704-x
- `[widyasari2020]` Widyasari, Ratnadira, Sim, Sheng Qin, Lok, Camellia, Qi, Haodi, Phan, Jack, Tay, Qijin, Tan, Constance, Wee, Fiona, Tan, Jodie Ethelda, Yieh, Yuheng, Goh, Brian, Thung, Ferdian, Kang, Hong Jin, Hoang, Thong, Lo, David & Ouh, Eng Lieh. 2020. BugsInPy: a database of existing bugs in Python programs to enable controlled testing and debugging studies. Proceedings of the 28th ACM Joint Meeting on European Software Engineering Conference and Symposium on the Foundations of Software Engineering, pp. 1556-1560. https://doi.org/10.1145/3368089.3417943
- `[dey2020biman]` Dey, Tapajit, Mousavi, Sara, Ponce, Eduardo, Fry, Tanner, Vasilescu, Bogdan, Filippova, Anna & Mockus, Audris. 2020. Detecting and Characterizing Bots that Commit Code. Proceedings of the 17th International Conference on Mining Software Repositories, pp. 209-219. https://doi.org/10.1145/3379597.3387478
- `[gold2022]` Gold, Nicolas E. & Krinke, Jens. 2021. Ethics in the mining of software repositories. Empirical Software Engineering 27. https://doi.org/10.1007/s10664-021-10057-7
- `[rosa2021]` Rosa, Giovanni, Pascarella, Luca, Scalabrino, Simone, Tufano, Rosalia, Bavota, Gabriele, Lanza, Michele & Oliveto, Rocco. 2021. Evaluating SZZ Implementations Through a Developer-Informed Oracle. 2021 IEEE/ACM 43rd International Conference on Software Engineering (ICSE), pp. 436-447. https://doi.org/10.1109/icse43902.2021.00049
- `[golzadeh2021]` Golzadeh, Mehdi, Decan, Alexandre, Legay, Damien & Mens, Tom. 2021. A ground-truth dataset and classification model for detecting bots in GitHub issue and PR comments. Journal of Systems and Software 175, pp. 110911. https://doi.org/10.1016/j.jss.2021.110911
- `[baltes2022]` Baltes, Sebastian & Ralph, Paul. 2022. Sampling in software engineering research: a critical review and guidelines. Empirical Software Engineering 27. https://doi.org/10.1007/s10664-021-10072-8
- `[islam2024pymig]` Islam, Mohayeminul, Jha, Ajay Kumar, Nadi, Sarah & Akhmetov, Ildar. 2023. PyMigBench: A Benchmark for Python Library Migration. 2023 IEEE/ACM 20th International Conference on Mining Software Repositories (MSR), pp. 511-515. https://doi.org/10.1109/msr59073.2023.00075
- `[jain2025lcb]` Jain, Naman, Han, King, Gu, Alex, Li, Wen-Ding, Yan, Fanjia, Zhang, Tianjun, Wang, Sida, Solar-Lezama, Armando, Sen, Koushik & Stoica, Ion. 2024. LiveCodeBench: Holistic and Contamination Free Evaluation of Large Language Models for Code. arXiv:2403.07974v2 [ICLR 2025].
- `[riddell2024]` Riddell, Martin, Ni, Ansong & Cohan, Arman. 2024. Quantifying Contamination in Evaluating Code Generation Capabilities of Language Models. Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), pp. 14116-14137. https://doi.org/10.18653/v1/2024.acl-long.761
- `[alkaswan2024]` Al-Kaswan, Ali, Izadi, Maliheh & van Deursen, Arie. 2024. Traces of Memorisation in Large Language Models for Code. Proceedings of the IEEE/ACM 46th International Conference on Software Engineering, pp. 1-12. https://doi.org/10.1145/3597503.3639133
- `[shi2025]` Shi, Yuling, Zhang, Hongyu, Wan, Chengcheng & Gu, Xiaodong. 2024. Between Lines of Code: Unraveling the Distinct Patterns of Machine and Human Programmers. arXiv:2401.06461v5 [ICSE 2025].
- `[suh2025]` Suh, Hyunjae, Tafreshipour, Mahan, Li, Jiawei, Bhattiprolu, Adithya & Ahmed, Iftekhar. 2025. An Empirical Study on Automatically Detecting AI-Generated Source Code: How Far are We?. 2025 IEEE/ACM 47th International Conference on Software Engineering (ICSE), pp. 859-871. https://doi.org/10.1109/icse55347.2025.00064
- `[borg2026]` Borg, Markus, Hewett, Dave, Hagatulah, Nadim, Couderc, Noric, Söderberg, Emma, Graham, Donald, Kini, Uttam & Farley, Dave. 2025. Echoes of AI: Investigating the Downstream Effects of AI Assistants on Software Maintainability. arXiv:2507.00788v3 [EMSE 2026].

---

## Where the record and our notes disagree

Read these before citing:

1. **reaper** — the DOI that matches the text we actually read is the **PeerJ preprint**
   (`10.7287/peerj.preprints.2617v1`, 2016). The published EMSE 2017 article is
   `10.1007/s10664-017-9512-6`. Every reaper number in our stage-1 document comes from the
   preprint, so cite the preprint for those figures, or re-read the published version first.
2. **Borg et al., *Echoes of AI*** — our notes say EMSE 2026. The preprint describes itself as
   a registered report with **in-principle acceptance at ICSME 2025**. One of the two is wrong;
   confirm before citing.
3. **AIDev, LiveCodeBench, The Stack, StarCoder** — our notes give MSR 2026, ICLR 2025 and
   TMLR 2023 respectively, but none of those preprints state a venue. The arXiv record is what
   we verified; treat the venue as unconfirmed.
4. **SWE-bench (ICLR 2024)**, **DetectCodeGPT (ICSE 2025)**, **Xu et al. (TOSEM)** and
   **Robbes et al. (MSR 2026)** do state their acceptance on the preprint — those venues are
   confirmed.

