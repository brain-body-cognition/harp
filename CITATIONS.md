# Citing HARP sources

Cite HARP itself using [CITATION.cff](CITATION.cff) and every source you used.
`hard_data.cite(connection, *datasets, format="apa")` returns the APA references
for the datasets you name, and `format="bibtex"` returns the matching entries
from the archive’s linked CSL metadata; [references.bib](references.bib) preserves the source bibliography. PhysioNet sources include PhysioNet's
standard platform citation, as each PhysioNet record requests.

## Datasets

| Dataset | Source | Licence | BibTeX keys | Harmonisation notes |
|---|---|---|---|---|
| [apnea_ecg](https://physionet.org/content/apnea-ecg/1.0.0/) | Apnea-ECG Database | ODC-By 1.0 | penzel2000apneaecgdb, penzel2000apneaecg, pollard2026physionet |  |
| [auricle](https://physionet.org/content/auricle/1.0.1/) | Auricle multimodal wearable cardiovascular dataset | ODC-By 1.0 | christofferson2026auricledata, pollard2026physionet | 1 kHz BIOPAC respiration, ECG, dual PPG, chest IMU, continuous BP, and CNAP calibration mask. |
| [barcelona_sicu](https://doi.org/10.13026/hgz9-s056) | Barcelona surgical ICU physiological signals | CC BY 4.0 | marrerogarcia2026barcelonadata, pollard2026physionet | Spontaneous-breathing active-CO2 subset with paired capnography, PPG, invasive ABP, and ECG. |
| [bbbd](https://doi.org/10.5281/zenodo.24024314) | Brain, Body, and Behavior Dataset | CC BY 4.0 | madsen2026bbbddata, madsen2026bbbd |  |
| [bidmc](https://physionet.org/content/bidmc/1.0.0/) | BIDMC PPG and Respiration | ODC-By 1.0 plus accompanying modified-data notice | pimentel2018bidmcdata, pimentel2017respiratoryrate, pollard2026physionet | Modified PhysioNet data. Keep the notice in data/notices/bidmc.txt with redistributed copies. |
| [boas](https://openneuro.org/datasets/ds005555/versions/1.1.3) | Bitbrain Open Access Sleep | CC0 | lopezlarraz2026boasopenneuro, lopezlarraz2026boasnemar | NEMAR recordings linked to participants through the OpenNeuro crosswalk. Repeated nights are kept. |
| [canterbury](https://doi.org/10.13026/xczc-3662) | Simulated obstructive disease | CC BY 4.0 | clifton2023obstructivedata, pollard2026physionet |  |
| [capslpdb](https://physionet.org/content/capslpdb/1.0.0/) | CAP Sleep Database | ODC-By 1.0 | terzano2001capslpdbdata, terzano2001capatlas, pollard2026physionet | Recordings with a respiratory waveform only. |
| [challenge](https://physionet.org/content/challenge-2018/1.0.0/) | PhysioNet/CinC Challenge 2018 | ODC-By 1.0 | ghassemi2022challengedata, ghassemi2018snooze, pollard2026physionet | Training subset. |
| [cpap](https://doi.org/10.13026/25q9-y416) | CPAP pressure, flow and circumferences | CC BY 4.0 | guy2023cpapdata, pollard2026physionet |  |
| [ds000030](https://doi.org/10.18112/openneuro.ds000030.v1.0.0) | UCLA CNP LA5c | CC0 | bilder2020ucla, poldrack2016phenome | Breath-hold cues shifted by the BIDS StartTime onto the waveform clock. Original onsets kept in details. |
| [ds000113](https://openneuro.org/datasets/ds000113) | StudyForrest | ODC PDDL 1.0 | hanke2018forrestdata, hanke2014forrest | v0.5.0 only; removed in v0.6.0 because upstream respiratory duplicates cardiac bit-for-bit (HARP-E0025). |
| [ds002785](https://doi.org/10.18112/openneuro.ds002785.v2.0.0) | AOMIC-PIOP1 | CC0 | snoek2020piop1, snoek2021aomic | Records identified as minors excluded. |
| [ds002790](https://doi.org/10.18112/openneuro.ds002790.v2.0.0) | AOMIC-PIOP2 | CC0 | snoek2020piop2, snoek2021aomic | Records identified as minors excluded. |
| [ds003872](https://openneuro.org/datasets/ds003872/versions/1.0.0) | Reading Brain L2 Adults | CC0 | li2021readingbrainl2, li2019readingcomprehension, follmer2018stem |  |
| [ds003974](https://openneuro.org/datasets/ds003974/versions/3.0.0) | Reading Brain L1 Adults | CC0 | li2022readingbrainl1, li2019readingcomprehension, follmer2018stem |  |
| [ds005418](https://doi.org/10.18112/openneuro.ds005418.v3.2.0) | CO₂ cerebrovascular reactivity | CC0 | rovai2024cvrdata | `rawflow` relabelled from m³/s to L/min with samples unchanged. Measured `co2_mask_arrival` events added beside valve commands. |
| [fantasia](https://physionet.org/content/fantasia/1.0.0/) | Fantasia Database | ODC-By 1.0 | iyengar2003fantasiadata, iyengar1996fantasia, pollard2026physionet | Healthy young and older adults at supine rest with respiration, ECG, and continuous noninvasive BP in 20 subjects. |
| [grip](https://doi.org/10.18112/openneuro.ds004662.v1.1.0) | Grip task capnography (ds004662) | CC0 | reddy2023gripdata, reddy2024denoising |  |
| [peep](https://doi.org/10.13026/d767-e709) | PEEP and expiratory occlusion | CC BY 4.0 | guy2023peepdata, pollard2026physionet |  |
| [perl2019](https://doi.org/10.5281/zenodo.3871482) | Perl et al. nasal airflow | CC BY 4.0 | perl2019data, perl2019inhalation |  |
| [psg_ipa](https://physionet.org/content/psg-ipa/1.0.0/) | PSG-IPA inter-scorer database | CC BY 4.0 | alvarezestevez2026psgipadata, alvarezestevez2022scoring, pollard2026physionet | All nights with annotations from every scorer. |
| [schumann](https://doi.org/10.6084/m9.figshare.26359453.v1) | One-week cardiorespiratory retest | CC BY 4.0 | schumann2024retestdata, schumann2025retest |  |
| [shafiq](https://doi.org/10.6084/m9.figshare.c.3258022.v1) | Multimodal chest surface motion | CC0 | veluvolu2017chestdata, shafiq2017chest | Participant links and belt exclusions follow the authors' Table 3. |
| [szymanski](https://doi.org/10.34808/ray2-4g53) | Respiratory rhythm phases | CC0 | szymanski2025rhythmdata, szymanski2025rhythm |  |
| [ucddb](https://physionet.org/content/ucddb/1.0.0/) | UCD Sleep Apnea Database | ODC-By 1.0 | mcnicholas2004ucddbdata, pollard2026physionet |  |
| [wearable](https://doi.org/10.5281/zenodo.22101287) | Wearable belt sensors | CC BY 4.0 | alsagri2026wearabledata |  |

## Supplementary sources

| Dataset | Source | Licence | BibTeX keys | Harmonisation notes |
|---|---|---|---|---|
| [uryga](https://doi.org/10.5281/zenodo.12806431) | Uryga et al. EtCO2 summary tables | CC0 1.0 | uryga2024nonlineardata, uryga2024linearvsnonlineardata, uryga2024linearvsnonlineardataupdated, uryga2024nonlinear, uryga2024controlledbreathing | Summary tables only. Deposited column headings give no units. |
| [phrenic](https://github.com/brain-body-cognition/phrenic) | phrenic direct respiratory extractor | MIT | lindsay2026phrenic | Direct-sensor breaths, derived events, and QC extracted with v0.7.0 (commit 7c25f0c). |
| [neuroresp](https://doi.org/10.5281/zenodo.24832244) | neuroresp breath extractor | MIT | lindsay2026neuroresp | Indirect fMRI/MEG/fNIRS recovery and v0.5.0 breaths extracted with commit 524580d. |

## References

Alsagri, R., White, N. M., Wilde, A., Farrahi, K., & Dushianthan, A. (2026). *Respiratory dataset from three different wearable belt sensors across five breathing activities* (Version 3) \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.22101287>

Alsagri, R., Wilde, A., Dushianthan, A., Farrahi, K., & White, N. M. (2026). A wearable respiratory dataset spanning clinical and asymptomatic adults. *Scientific Data*. <https://doi.org/10.1038/s41597-026-08572-7>

Alvarez-Estevez, D. (2026). *PSG-IPA: A PolySomnoGraphic Inter-scorer Performance Assessment database* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/esx0-nw71>

Alvarez-Estevez, D., & Rijsman, R. M. (2022). Computer-assisted analysis of polysomnographic recordings improves inter-scorer associated agreement and scoring times. *PLOS ONE*, *17*(9), e0275530. <https://doi.org/10.1371/journal.pone.0275530>

Bach, D. R., Naef, M., Deutschmann, M., Tyagarajan, S. K., & Quednow, B. B. (2019). *PsPM-DoxMem2: Pupil, SCR, ECG, EMG and respiration measurement in a classical pavlovian discriminant delay fear conditioning task, reminder under doxycycline/placebo, retention and re-learning* (Version 1.0.1) \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.3460921>

Bach, D. R., Näf, M., Deutschmann, M., Tyagarajan, S. K., & Quednow, B. B. (2019). Threat memory reminder under matrix metalloproteinase 9 inhibitor doxycycline globally reduces subsequent memory plasticity. *Journal of Neuroscience*, *39*(47), 9424–9434. <https://doi.org/10.1523/JNEUROSCI.1285-19.2019>

Bilder, R., Poldrack, R., Cannon, T., London, E., Freimer, N., Congdon, E., Karlsgodt, K., & Sabb, F. (2020). *UCLA Consortium for Neuropsychiatric Phenomics LA5c Study* (Version 1.0.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds000030.v1.0.0>

Christofferson, K., Bhalla, S., Kleinknecht, T., Varickanickal, J., Kim, B., De Luca, E., Simard, A., Ross, H., Cafazzo, J., & Mariakakis, A. (2026). *Auricle: A multimodal wearable sensing dataset for cardiovascular and hemodynamic assessment* (Version 1.0.1) \[Data set\]. PhysioNet. <https://doi.org/10.13026/pmet-th75>

Clifton, J. A., Guy, E. F. S., Caljé-van der Klei, T., Knopp, J., & Chase, J. G. (2023). *Simulated Obstructive Disease Respiratory Pressure and Flow* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/xczc-3662>

Dabbagh, A., Horn, U., Kaptan, M., Mildner, T., Müller, R., Lepsien, J., Weiskopf, N., Brooks, J. C. W., Finsterbusch, J., & Eippert, F. (2024). Reliability of task-based fMRI in the dorsal horn of the human spinal cord. *Imaging Neuroscience*, *2*. <https://doi.org/10.1162/imag_a_00273>

Follmer, D. J., Fang, S.-Y., Clariana, R. B., Meyer, B. J. F., & Li, P. (2018). What predicts adult readers’ understanding of STEM texts? *Reading and Writing*, *31*(1), 185–214. <https://doi.org/10.1007/s11145-017-9781-x>

Ghassemi, M., Moody, B., Lehman, L., Mark, R., & Clifford, G. D. (2022). *You Snooze You Win: The PhysioNet/Computing in Cardiology Challenge 2018* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/6phb-r450>

Ghassemi, M., Moody, B., Lehman, L., Song, C., Li, Q., Sun, H., Westover, B., & Clifford, G. (2018). You snooze, you win: The PhysioNet/Computing in Cardiology Challenge 2018. *2018 Computing in Cardiology Conference (CinC)*, *45*. <https://doi.org/10.22489/CinC.2018.049>

Guy, E. F. S., Clifton, J. A., Caljé-van der Klei, T., Chen, R., Knopp, J., Moeller, K., & Chase, J. G. (2023). *Respiratory dataset from PEEP study with expiratory occlusion* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/d767-e709>

Guy, E. F. S., Knopp, J., Lerios, T., & Chase, J. G. (2023). *Pressure, flow, and dynamic thoraco-abdominal circumferences data for adults breathing under CPAP therapy* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/25q9-y416>

Hanke, M., Baumgartner, F. J., Ibe, P., Kaule, F. R., Pollmann, S., Speck, O., Zinke, W., & Stadler, J. (2014). A high-resolution 7-Tesla fMRI dataset from complex natural stimulation with an audio movie. *Scientific Data*, *1*, 140003. <https://doi.org/10.1038/sdata.2014.3>

Hanke, M., Baumgartner, F. J., Ibe, P., Kaule, F. R., Pollmann, S., Speck, O., Zinke, W., & Stadler, J. (2018). *Forrest Gump* (Version 1.3.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds000113.v1.3.0>

Iyengar, N., Peng, C.-K., Morin, R., Goldberger, A. L., & Lipsitz, L. A. (1996). Age-related alterations in the fractal scaling of cardiac interbeat interval dynamics. *American Journal of Physiology-Regulatory, Integrative and Comparative Physiology*, *271*(4), R1078–R1084. <https://doi.org/10.1152/ajpregu.1996.271.4.R1078>

Iyengar, N., Peng, C.-K., Morin, R., Goldberger, A. L., & Lipsitz, L. A. (2003). *Fantasia database* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/C2RG61>

Kluger, D. S., Gross, J., & Keitel, C. (2024). A dynamic link between respiration and arousal. *The Journal of Neuroscience*, *44*(47), e1173242024. <https://doi.org/10.1523/jneurosci.1173-24.2024>

Lee, H.-C., & Jung, C.-W. (2022). *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/czw8-9p62>

Lee, H.-C., Park, Y., Yoon, S. B., Yang, S. M., Park, D., & Jung, C.-W. (2022). VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients. *Scientific Data*, *9*, 279. <https://doi.org/10.1038/s41597-022-01411-5>

Li, P., & Clariana, R. B. (2019). Reading comprehension in L1 and L2: An integrative approach. *Journal of Neurolinguistics*, *50*, 94–105. <https://doi.org/10.1016/j.jneuroling.2018.03.005>

Li, P., Hsu, C.-T., Schloss, B., Yu, A., Ma, L., Scotto, M., Seyfried, F., & Gu, C. (2021). *The Reading Brain Project L2 Adults* (Version 1.0.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds003872.v1.0.0>

Li, P., Hsu, C.-T., Schloss, B., Yu, A., Ma, L., Scotto, M., Seyfried, F., & Gu, C. (2022). *The Reading Brain Project L1 Adults* (Version 3.0.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds003974.v3.0.0>

Lindsay, S. (2026a). *neuroresp* (Version 0.1.1, commit 524580d3cc6f345ff36f451ef0517d05337da457) \[Computer software\]. Zenodo. <https://doi.org/10.5281/zenodo.24832244>

Lindsay, S. (2026b). *phrenic* (Version 0.7.0, commit 7c25f0c60f3d05c255b4aa3749469ce8e0d9a8a7) \[Computer software\]. GitHub. <https://github.com/brain-body-cognition/phrenic>

López-Larraz, E., Sierra-Torralba, M., Clemente, S., Fierro, G., Oriol, D., Minguez, J., Montesano, L., & Klinzing, J. G. (2026a). *The Bitbrain Open Access Sleep (BOAS) dataset* (Version 1.0.0) \[Data set\]. NEMAR. <https://doi.org/10.82901/nemar.on005555.v1.0.0>

López-Larraz, E., Sierra-Torralba, M., Clemente, S., Fierro, G., Oriol, D., Minguez, J., Montesano, L., & Klinzing, J. G. (2026b). *The Bitbrain Open Access Sleep (BOAS) dataset* (Version 1.1.3) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds005555.v1.1.3>

Madsen, J., Kuppa, N., & Parra, L. (2026a). *The Brain, Body, and Behavior Dataset (BBBD): Multimodal recordings during educational videos* (Version 1.2) \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.24024314>

Madsen, J., Kuppa, N., & Parra, L. C. (2026b). The Brain, Body, and Behavior Dataset (BBBD): Multimodal recordings during educational videos. *Scientific Data*, *13*, 920. <https://doi.org/10.1038/s41597-026-07215-1>

Marrero Garcia, R., Cayuela Perez, R., Munoz Rojas, G., Carraminana, A., Jacas, A., Capdevila, A., Alandes, A., Vallverdu Martinez, J., Zattera, L., Barbeta, E., Mercadal, J., Penafiel Macias, P. A., Borrat Frigola, X., & Ferrando, C. (2026). *Continuous high-density physiological signals from a surgical intensive care unit at hospital clinic de barcelona* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/hgz9-s056>

McNicholas, W., Doherty, L., Ryan, S., Garvey, J., Boyle, P., & Chua, E. (2004). *St. Vincent’s University Hospital / University College Dublin Sleep Apnea Database* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/C26C7D>

Penzel, T., Moody, G. B., Mark, R. G., Goldberger, A. L., & Peter, J. H. (2000a). *Apnea-ECG Database* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/C23W2R>

Penzel, T., Moody, G. B., Mark, R. G., Goldberger, A. L., & Peter, J. H. (2000b). The Apnea-ECG database. *Computers in Cardiology 2000*, *27*, 255–258. <https://doi.org/10.1109/CIC.2000.898505>

Perl, O., Ravia, A., Rubinson, M., Eisen, A., Soroka, T., Mor, N., Secundo, L., & Sobel, N. (2019a). Human non-olfactory cognition phase-locked with inhalation. *Nature Human Behaviour*, *3*(5), 501–512. <https://doi.org/10.1038/s41562-019-0556-z>

Perl, O., Ravia, A., Rubinson, M., Eisen, A., Soroka, T., Mor, N., Secundo, L., & Sobel, N. (2019b). *Supplementary materials for Perl et al 2019* \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.3871482>

Pimentel, M. A. F., Johnson, A. E. W., Charlton, P. H., Birrenkott, D., Watkinson, P. J., Tarassenko, L., & Clifton, D. A. (2017). Toward a robust estimation of respiratory rate from pulse oximeters. *IEEE Transactions on Biomedical Engineering*, *64*(8), 1914–1923. <https://doi.org/10.1109/TBME.2016.2613124>

Pimentel, M., Johnson, A. E. W., Charlton, P., Birrenkott, D., Watkinson, P., Tarassenko, L., & Clifton, D. (2018). *BIDMC PPG and Respiration Dataset* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/C2208R>

Poldrack, R. A., Congdon, E., Triplett, W., Gorgolewski, K. J., Karlsgodt, K. H., Mumford, J. A., Sabb, F. W., Freimer, N. B., London, E. D., Cannon, T. D., & Bilder, R. M. (2016). A phenome-wide examination of neural and cognitive function. *Scientific Data*, *3*, 160110. <https://doi.org/10.1038/sdata.2016.110>

Pollard, T., Moody, B. E., Lehman, L. H., Gow, B. J., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. *Nature Health*, *1*(8), 792–795. <https://doi.org/10.1038/s44360-026-00096-z>

Reddy, N. A., Zvolanek, K. M., & Bright, M. G. (2023). *Denoising task-correlated head motion from motor-task fMRI data with multi-echo ICA* (Version 1.1.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds004662.v1.1.0>

Reddy, N. A., Zvolanek, K. M., Moia, S., Caballero-Gaudes, C., & Bright, M. G. (2024). Denoising task-correlated head motion from motor-task fMRI data with multi-echo ICA. *Imaging Neuroscience*, *2*, imag-2-00057. <https://doi.org/10.1162/imag_a_00057>

Rovai, A., Lolli, V., De Tiège, X., Trotta, N., & Goldman, S. (2024). *Cerebrovascular Reactivity: CO2 inhalation and resting state comparisons* (Version 3.2.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds005418.v3.2.0>

Rovai, A., Lolli, V., Trotta, N., Goldman, S., & De Tiège, X. (2024). CVRmap—a complete cerebrovascular reactivity mapping post-processing BIDS toolbox. *Scientific Reports*, *14*, 7252. <https://doi.org/10.1038/s41598-024-57572-3>

Schaefer, M., Mathôt, S., Lundqvist, M., Lundström, J. N., & Arshamian, A. (2025). The pupillary respiratory‐phase response: Pupil size is smallest around inhalation onset and largest during exhalation. *The Journal of Physiology*, *603*(6), 1607–1625. <https://doi.org/10.1113/jp287205>

Schumann, A., Lukas, F., Rieger, K., Gupta, Y., & Bär, K.-J. (2024). *One-week test-retest stability of heart rate variability* (Version 1) \[Data set\]. figshare. <https://doi.org/10.6084/m9.figshare.26359453.v1>

Schumann, A., Lukas, F., Rieger, K., Gupta, Y., & Bär, K.-J. (2025). One-week test-retest recordings of resting cardiorespiratory data for reliability analysis. *Scientific Data*, *12*, 12. <https://doi.org/10.1038/s41597-024-04303-y>

Shafiq, G., & Veluvolu, K. C. (2017). Multimodal chest surface motion data for respiratory and cardiovascular monitoring applications. *Scientific Data*, *4*, 170052. <https://doi.org/10.1038/sdata.2017.52>

Snoek, L., van der Miesen, M. M., Beemsterboer, T., van der Leij, A., Eigenhuis, A., & Scholte, H. S. (2021). The Amsterdam Open MRI Collection, a set of multimodal MRI datasets for individual difference analyses. *Scientific Data*, *8*, 85. <https://doi.org/10.1038/s41597-021-00870-6>

Snoek, L., van der Miesen, M., van der Leij, A., Beemsterboer, T., Eigenhuis, A., & Scholte, S. (2020a). *AOMIC-PIOP1* (Version 2.0.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds002785.v2.0.0>

Snoek, L., van der Miesen, M., van der Leij, A., Beemsterboer, T., Eigenhuis, A., & Scholte, S. (2020b). *AOMIC-PIOP2* (Version 2.0.0) \[Data set\]. OpenNeuro. <https://doi.org/10.18112/openneuro.ds002790.v2.0.0>

Stetza, L., & Kayser, C. (2026). Spontaneous perceptual reversals are accompanied by systematic changes in pupil size but not respiration phase. *Scientific Reports*, *16*(1). <https://doi.org/10.1038/s41598-026-53388-5>

Szymański, J. (2025). *Respiratory Rythm Phases Classifiction Dataset* \[Data set\]. Gdańsk University of Technology. <https://doi.org/10.34808/ray2-4g53>

Szymański, J., Szefler, M., Karski, K., Krawczak, F., & Jankowski, D. (2025). Parallel datasets for classification of respiratory rhythm phases. *Scientific Data*, *12*, 346. <https://doi.org/10.1038/s41597-025-04625-5>

Terzano, M. G., Parrino, L., Sherieri, A., Chervin, R., Chokroverty, S., Guilleminault, C., Hirshkowitz, M., Mahowald, M., Moldofsky, H., Rosa, A., Thomas, R., & Walters, A. (2001a). Atlas, rules, and recording techniques for the scoring of cyclic alternating pattern (CAP) in human sleep. *Sleep Medicine*, *2*(6), 537–553. <https://doi.org/10.1016/S1389-9457(01)00149-6>

Terzano, M. G., Parrino, L., Sherieri, A., Chervin, R., Chokroverty, S., Guilleminault, C., Hirshkowitz, M., Mahowald, M., Moldofsky, H., Rosa, A., Thomas, R., & Walters, A. (2001b). *CAP Sleep Database* (Version 1.0.0) \[Data set\]. PhysioNet. <https://doi.org/10.13026/C2VC79>

Uryga, A., Najda, M., Berent, I., Mataczyński, C., Urbański, P., Kasprowicz, M., & Buchner, T. (2024). The impact of controlled breathing on autonomic nervous system modulation: analysis using phase-rectified signal averaging, entropy and heart rate variability. *Physiological Measurement*, *45*(9), 095004. <https://doi.org/10.1088/1361-6579/ad7778>

Uryga, A., Najdek, M., Najda, M., Mataczyński, C., & Buchner, T. (2024). Nonlinear method to assess autonomic modulation during controlled breathing. *2024 13th Conference of the European Study Group on Cardiovascular Oscillations (ESGCO)*, 1–2. <https://doi.org/10.1109/ESGCO63003.2024.10766976>

Uryga, A., Najdek, M., Najda, M., Urbański, P., Mataczyński, C., & Buchner, T. (2024). *Nonlinear method to assess autonomic modulation during controlled breathing: dataset* \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.12806431>

Uryga, A., Urbański, P., Najda, M., Mataczyński, C., Szczepański, T., & Kasprowicz, M. (2024a). *Linear vs. non-linear metrics of Autonomic Nervous System: study on healthy volunteers during controlled breathing* \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.12808386>

Uryga, A., Urbański, P., Najda, M., Mataczyński, C., Szczepański, T., & Kasprowicz, M. (2024b). *Linear vs. non-linear metrics of Autonomic Nervous System: study on healthy volunteers during controlled breathing* \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.11260368>

Veluvolu, K. C., & Shafiq, G. (2017). *Multimodal chest surface motion data for respiratory and cardiovascular monitoring applications* \[Data set\]. Figshare. <https://doi.org/10.6084/m9.figshare.c.3258022.v1>

Zimmermann, J., & Bach, D. R. (2020). Impact of a reminder/extinction procedure on threat-conditioned pupil size and skin conductance responses. *Learning & Memory*, *27*(4), 164–172. <https://doi.org/10.1101/lm.050211.119>

Zimmermann, J., Sporrer, J., & Bach, D. R. (2021). *PsPM-FER02: PSR, SCR, ECG and respiration measurements from a 3 conditions x 3 experimental sessions repeated-measures design to assess the return of fear* (Version 1.1.0) \[Data set\]. Zenodo. <https://doi.org/10.5281/zenodo.5573760>

## Additional local respiratory–pupil source adapters

- **schaefer** — Schaefer, M., Mathôt, S., Lundqvist, M., Lundström, J. N., Arshamian, A. (2025). The pupillary respiratory‐phase response: pupil size is smallest around inhalation onset and largest during exhalation. *The Journal of Physiology*, 603. https://doi.org/10.1113/jp287205 Release: https://osf.io/nk7zh/. CC BY 4.0 OSF metadata; view-only deposit held locally.
- **kluger** — Kluger, D. S., Gross, J., Keitel, C. (2024). A Dynamic Link between Respiration and Arousal. *The Journal of Neuroscience*, 44. https://doi.org/10.1523/jneurosci.1173-24.2024 Release: https://osf.io/ysb3g/. Public OSF deposit; no explicit data licence; local only.
- **spinal_heat** — Dabbagh, A., Horn, U., Kaptan, M., Mildner, T., Müller, R., Lepsien, J., Weiskopf, N., Brooks, J. C., Finsterbusch, J., Eippert, F. (2024). Reliability of task-based fMRI in the dorsal horn of the human spinal cord. *Imaging Neuroscience*, 2. https://doi.org/10.1162/imag_a_00273 Release: https://openneuro.org/datasets/ds004926/versions/1.3.1. CC0 1.0 (OpenNeuro dataset_description.json).
- **stetza_kayser** — Stetza, L., Kayser, C. (2026). Spontaneous perceptual reversals are accompanied by systematic changes in pupil size but not respiration phase. *Scientific Reports*, 16. https://doi.org/10.1038/s41598-026-53388-5 Release: https://doi.org/10.5281/zenodo.17868201. Open Zenodo MIT software deposit; raw-data redistribution scope unconfirmed.

- **vitaldb** — Lee, H.-C., Park, Y., Yoon, S. B., Yang, S. M., Park, D., & Jung, C.-W. (2022). VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients. *Scientific Data*, 9, 279. https://doi.org/10.1038/s41597-022-01411-5 Data: Lee, H.-C., & Jung, C.-W. (2022). *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients* (Version 1.0.0) [Data set]. PhysioNet. https://doi.org/10.13026/czw8-9p62 Local completion only (CC BY-NC-SA 4.0).

- **pspm_fer02** — Zimmermann, J., & Bach, D. R. (2020). Impact of a reminder/extinction procedure on threat-conditioned pupil size and skin conductance responses. *Learning & Memory*, 27(4), 164–172. https://doi.org/10.1101/lm.050211.119 Data: Zimmermann, J., Sporrer, J., & Bach, D. R. (2021). *PsPM-FER02: PSR, SCR, ECG and respiration measurements from a 3 conditions x 3 experimental sessions repeated-measures design to assess the return of fear* (Version 1.1.0) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.5573760 Source: CC BY 4.0.

- **pspm_doxmem2** — Bach, D. R., Näf, M., Deutschmann, M., Tyagarajan, S. K., & Quednow, B. B. (2019). Threat memory reminder under matrix metalloproteinase 9 inhibitor doxycycline globally reduces subsequent memory plasticity. *Journal of Neuroscience*, 39(47), 9424–9434. https://doi.org/10.1523/JNEUROSCI.1285-19.2019 Data: Bach, D. R., Naef, M., Deutschmann, M., Tyagarajan, S. K., & Quednow, B. B. (2019). *PsPM-DoxMem2: Pupil, SCR, ECG, EMG and respiration measurement in a classical pavlovian discriminant delay fear conditioning task, reminder under doxycycline/placebo, retention and re-learning* (Version 1.0.1) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.3460921 Source: CC BY 4.0.
