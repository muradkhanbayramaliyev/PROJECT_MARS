# PROJECT MARS — ARES-01 Bərpa Sistemi

ARES-01 koloniyasının sensor məlumatlarını təmizləyən, resurs riskini hesablayan,
10 saatlıq hədəfə çatan strategiyanı seçən və nəticələri HTML hesabatı ilə təqdim
edən Python proqramı. Yalnız standart kitabxana istifadə olunur (pandas/API yoxdur).

## Komanda

| Üzv | Vəzifə |
| --- | --- |
| _(Muradxan Bayramaliyev)_ | Data təmizləmə (`normalization.py`) |
| _(Muradxan Bayramaliyev)_ | Resurs analizi və strategiya (`resources.py`, `strategy.py`) |
| _(Lalə Səlimova)_ | Hesabat və təqdimat (`report.py`, `main.py`) |

> `mission_result.json` faylındakı `team` sahəsini komanda adı ilə əvəz edin:
> `python main.py --team "Komanda adı"` və ya `main.py` faylındakı `DEFAULT_TEAM`.

## İşə salma

```bash
python main.py
```

Lazım olduqda parametrlər:

```bash
python main.py --team "Komanda adı" --actions A5,A6,A2,A4
python main.py --data-dir PROJECT_MARS_Dataset_Yekun --out-dir .
```

Testlər:

```bash
python tests.py
# və ya
python -m unittest -v tests
```

## Fayl strukturu

| Fayl | Məzmun |
| --- | --- |
| `main.py` | `MissionManager` class-ı, CLI, bütün mərhələlərin ardıcıllığı |
| `normalization.py` | Sensor CSV oxunması, tarix/rəqəm parsingi, təmizləmə, sektor statistikası, təmiz CSV ixracı |
| `resources.py` | `Resource` class-ı (ehtiyat faizi, qalan saat, risk səviyyəsi), sektor/resurs oxuyucuları |
| `strategy.py` | `Strategy` və `EnergyPlan` class-ları, tədbir kodlarının yoxlanması, plan müqayisəsi |
| `report.py` | `report.html` və `mission_result.json` generasiyası (bütün rəqəmlər hesablanır) |
| `tests.py` | 16 test ssenarisi (unittest) |
| `presentation.py` | Animasiyalı təqdimat generatoru (14 slayd, rəqəmlər pipeline-dan gəlir) |
| `presentation.css` / `presentation.js` | Təqdimatın üslubu və animasiya/naviqasiya skripti (generator onları inline yerləşdirir) |
| `streamlit_app.py` | Təqdimatın Streamlit versiyası (eyni slaydlar + 4 ədəd 3D səhnə, interaktiv parametrlər) |
| `streamlit_3d.py` | 3D Plotly fiqurları: fırlanan Mars qlobu, sensor buludu, resurs və koloniya barları |
| `streamlit.css` | Streamlit səhifəsi üçün üslub qatı |
| `.streamlit/config.toml` | Streamlit mövzusu (tünd Mars palitrası) və server ayarları |
| `sensors_clean.csv` | Təmizlənmiş sensor qeydləri (proqram özü yaradır) |
| `report.html` | Avtomatik yaradılan hesabat |
| `presentation.html` | Animasiyalı təqdimat (bir fayl, oflayn işləyir) |
| `mission_result.json` | Brifinqdə tələb olunan nəticə faylı |

### Class-lar (3+)

1. **`Resource`** — cari ehtiyat, tutum, istehlak; `percent_remaining`,
   `hours_remaining`, `risk_level` xassələri.
2. **`Strategy`** — tədbirin enerji təsiri və mənfi tərəfi; `effect_label` xassəsi.
3. **`EnergyPlan`** — seçilmiş tədbirlərin enerjiyə təsiri: yeni ehtiyat, yeni
   istehlak, enerji müddəti, koloniya müddəti və status.
4. **`MissionManager`** — yükləmə, təmizləmə, planlaşdırma, hesabat və çıxış
   fayllarını idarə edir.

### Metodlardan ayrı funksiyalar (5+)

`read_sensor_rows`, `parse_timestamp`, `parse_value`, `normalize_record`,
`normalize_records`, `sensor_statistics`, `write_clean_csv`, `read_csv_dicts`,
`read_number`, `read_resources`, `read_sectors`, `total_population`,
`find_resource`, `least_hours_resource`, `read_strategies`, `select_strategies`,
`compare_plans`, `format_number`, `format_delta`, `render_html`,
`build_mission_result`, `write_html_report`, `write_mission_result`,
`parse_args`, `parse_action_ids`, `main`.

Hamısı real olaraq oxuma, yoxlama, təmizləmə, analiz və hesabat mərhələlərində
istifadə olunur. `try/except` həm fayl oxunmasında (`FileNotFoundError`),
həm CLI-də (`ValueError`/`OSError`) tətbiq olunur.

## Data təmizləmə nəticəsi

`sensors_dirty.csv` — 1500 sətir:

| Nəticə | Say |
| --- | --- |
| Etibarlı qeyd | 1400 |
| Atılan | 100 |

Atılma səbəbləri: təkrar sətir 40, aralıqdan kənar dəyər 15, oxunmayan tarix 10,
qeyri-ədədi/sonlu olmayan dəyər 10, naməlum sektor 10, boş sətir 5, 7 sütundan
fərqli sətir 5, uyğun gəlməyən metric/vahid 5. Hər etibarsız sətir yalnız bir dəfə
sayılır; tam təkrar sətirlərin yalnız birincisi saxlanılır.

## Resurs analizi

| Resurs | Ehtiyat % | Qalan saat | Risk |
| --- | --- | --- | --- |
| oxygen (R001) | 38.00 % | 19.00 | MONITOR |
| energy (R002) | 24.00 % | 6.67 | WARNING |
| water (R003) | 57.00 % | 38.00 | STABLE |
| food (R004) | 71.00 % | 56.80 | STABLE |

Əhalinin cəmi 240 nəfərdir. Ən az qalan müddət enerjidədir (6.67 saat), buna görə
prioritet resurs enerjidir. Cari ehtiyat yalnız `resources.csv` faylından götürülür;
tarixi sensor göstəriciləri cəmlənmir.

## Seçilmiş strategiya

**A5 + A6 + A2 + A4** — ehtiyat batareyanı aktivləşdir (+300 kWh), günəş panellərini
bərpa et (−25 kWh/saat), logistikanı məhdudlaşdır (−15 kWh/saat), yaşayışda qənaət
rejimi (−10 kWh/saat).

| Göstərici | Əvvəl | Sonra |
| --- | --- | --- |
| Enerji ehtiyatı | 1200.00 kWh | 1500.00 kWh |
| Ehtiyat faizi | 24.00 % | 30.00 % |
| Xalis istehlak | 180.00 kWh/saat | 130.00 kWh/saat |
| Enerji müddəti | 6.67 saat | 11.54 saat |
| Koloniya müddəti | 6.67 saat | 11.54 saat |
| Status | INSUFFICIENT | STABILIZED |

**Səbəb:** hədəf 10 saatdır və seçilmiş kombinasiya 11.54 saat verir (1.54 saat
marja). Daha çox qənaət verən variantlar (məsələn A1 + A2 + A5 + A6 → 12.50 saat)
mövcuddur, lakin onlar tədqiqat laboratoriyasının dayandırılması və ya istixananın
qənaət rejiminə keçməsi kimi daha ağır nəticələr tələb edir. Seçilmiş dörd tədbir
hədəfi ödədiyi üçün elmi fəaliyyət və qida istehsalı toxunulmaz qalır.

Mənfi tərəflər: ehtiyat batareya bir dəfəlik istifadə olunur, günəş panellərinin
bərpası texniki müdaxilə tələb edir, logistika zəifləyir və yaşayış komfortu azalır.
Bütün hesablamalar dəqiq qiymətlərlə aparılır, yuvarlaqlaşdırma yalnız göstərilən
rəqəmlərə (2 onluq) tətbiq olunur.

## Test nəticələri

`python tests.py` → **16 test, hamısı OK** (0.96 saniyə).

| Test ssenarisi | Yoxlanan |
| --- | --- |
| Boş fayl / yalnız başlıq olan fayl | `ValueError`, 0 sətir |
| Sərhəd dəyərləri (0, 100, −50, 60 və kənar dəyərlər) | sərhədlər daxil, kənar dəyərlər atılır |
| Təkrar sətirlər | yalnız birinci saxlanılır, qalanları sayılır |
| Hər etibarsız sətir üçün bir səbəb | boş, natamam, naməlum sektor, uyğunsuz metric, NaN/inf |
| Onluq vergül, `%` işarəsi, tarix formatları | üç tarix formatı vahid formata çevrilir |
| Sıfır istehlak | `hours_remaining = None`, risk STABLE |
| Boş ehtiyat | 0 saat, risk CRITICAL |
| Risk sərhədləri (6, 12, 24) | CRITICAL/WARNING/MONITOR/STABLE keçidləri |
| Etibarsız tədbir kodları | naməlum, təkrar, boş və 4-dən çox kod `ValueError` |
| Enerji planı əvvəl/sonra | 1200 → 1500 kWh, 180 → 130 kWh/saat |
| Hədəf sərhədi | dəqiq 10 saat STABILIZED, 9.99 saat INSUFFICIENT |
| Koloniya müddəti | ən qısa resurs seçilir |
| Tam pipeline (real dataset) | 1400/100, JSON sahələri, HTML, təmiz CSV |
| CLI səhv tədbir kodu | çıxış kodu 1 |
| Plan reytinqi | ən yaxşı kombinasiya 12.50 saat |

## Təqdimat (animasiyalı HTML)

```bash
python presentation.py
```

`presentation.html` yaradılır — 14 slayd, bir fayl, xarici kitabxana olmadan brauzerdə açılır.
Bütün rəqəmlər `main.py` pipeline-ından gəlir; heç bir rəqəm HTML-ə əl ilə yazılmır.
Defolt strategiya: **A5 + A6 + A3** (10.71 saat). `report.html` / `mission_result.json`
isə `main.py`-nin öz defoltu ilə (A5 + A6 + A2 + A4, 11.54 saat) qalır; eyni strategiya üçün
`python main.py --actions A5,A6,A3` işə salın.

| Slayd | Mövzu | Animasiya |
| --- | --- | --- |
| 1 | Titul: ARES-01 Bərpa Hesabatı | ulduz fonu, planet, qradient başlıq |
| 2 | Missiya: 240 nəfər, 4 resurs, 1500 sətir, 10 saat | rəqəm sayğacları |
| 3 | Data keyfiyyəti: 1500 → 1400 etibarlı / 100 atılan | sayğaclar + səbəb barları |
| 4 | Sektor statistikası (say/min/maks/orta) | sətir-sətir açılma |
| 5 | Arxitektura: modullar, class-lar, funksiyalar | ardıcıl node-lar və axın |
| 6 | 4 resurs və risk səviyyələri | ehtiyat barları, saat sayğacları |
| 7 | Enerji dar boğazı: 6.67 → 10 → 10.71 saat | hədəf xətti ilə barlar |
| 8 | A1–A6 tədbirləri, seçilmiş A3, A5, A6 işıqlandırılır | kartların pop animasiyası |
| 9 | Müqayisə: A5+A6+A3 daxil 6 variant | cədvəl sətir-sətir |
| 10 | Seçilmiş strategiya və əsaslandırma | maddə-maddə açılma |
| 11 | Əvvəl → sonra: 1200→1500 kWh, 180→140, 6.67→10.71 saat | sayğaclar əvvəlki qiymətdən yeni qiymətə keçir |
| 12 | 16 test · hamısı OK | işarələrin pop animasiyası |
| 13 | Demo: `python main.py` və `python tests.py` | terminalda yazı efektı (typewriter) |
| 14 | Yekun və təşəkkürlər | yekun sayğaclar |

İdarəetmə: `←` / `→` / `Space` / `PageUp` / `PageDown`, `Home` / `End`, mouse ilə sağ-alt düymələr,
mobil toxunuşda sürüşdürmə, `F` tam ekran. Konkret slayda birbaşa keçid: `presentation.html#6`.
Parametrlər: `--team "Komanda adı"`, `--actions A5,A6,A3` (defolt), `--out teqdimat.html`.

## Streamlit təqdimatı (3D animasiyalar)

```bash
pip install streamlit plotly
streamlit run streamlit_app.py
# və ya brauzeri açmadan:
python -m streamlit run streamlit_app.py --server.headless true
```

`http://localhost:8501` açılır. Eyni 14 slayd, eyni mətn və eyni rəqəmlər
(`presentation.py`-dakı slayd builder-ləri birbaşa çağırılır), üstəlik 4 ədəd 3D səhnə:

| Slayd | 3D səhnə | Animasiya |
| --- | --- | --- |
| 1 · Titul | Fırlanan 3D Mars qlobu, 5 sektor markeri (hover → sektor statistikası) | 360° orbit, Plotly WebGL |
| 3 · Data keyfiyyəti | 1400 etibarlı qeydin 3D sensor buludu (spiral, 5 sektor rəngi) | nöqtələr böyüyür + kamera fırlanır |
| 6 · Resurs analizi | 4 resursun qalan saatı 3D barlarda + hədəf müstəvisi | barlar 0-dan qalxır, kamera orbit |
| 7 · Dar boğaz | Baza / seçilmiş / maksimum koloniya müddəti 3D barlarda + 10 saatlıq hədəf müstəvisi | barlar qalxır, kamera orbit |

Sidebar vasitəsilə:

- **Slaydlar** siyahısı (eyni zamanda `?slide=6` ilə də açmaq olar);
- **Komanda adı** və **Tədbirlər** (maks. 4) — dəyişdikdə bütün rəqəmlər, cədvəllər və 3D səhnələr
  real pipeline ilə yenidən hesablanır;
- **Avtomatik keçid (12 san)** — slaydlar öz-özünə dəyişir.

3D qrafiklər Plotly.js-i CDN-dən yükləyir (internet lazımdır); internet olmadıqda
slaydların qalanı işləyir, tam oflayn təqdimat üçün `presentation.html` açılır.
Streamlit və Plotly yalnız təqdimat qatı üçündür — əsas pipeline (`main.py`, `tests.py`)
əvvəlki kimi yalnız standart kitabxana ilə işləyir.

## `mission_result.json` sahələri

| Sahə | Mənası |
| --- | --- |
| `team` | komanda adı |
| `valid` / `removed` | etibarlı və atılan qeyd sayı |
| `action_ids` | seçilmiş tədbir kodları |
| `energy_remaining` | yeni enerji ehtiyatı (kWh) |
| `energy_percent` | ehtiyatın tutuma faizi |
| `consumption` | yeni xalis istehlak (kWh/saat) |
| `hours_remaining` | enerji müddəti (saat) |
| `colony_hours` | bütün resursların ən qısa müddəti (saat) |
| `mission_status` | `STABILIZED` və ya `INSUFFICIENT` |

## Qəbul edilən qərarlar

- Təkrar sətirlər validasiyadan əvvəl aşkarlanır: eyni sətrin sonrakı nüsxələri
  `duplicate_row` kimi sayılır, çünki brifinq "tam təkrarlanan sətirlərin ilkini
  saxlayın" deyir.
- Sektor kodu böyük hərfə, metric adı kiçik hərfə çevrilir; boşluqlar silinir.
- `0` və sərhəd dəyərləri etibarlıdır; `NaN`, `inf`, boş və qeyri-ədədi dəyərlər
  etibarsızdır.
- `available = 0` → 0 saat; `consumption = 0` və ehtiyat müsbət → tükənmə yoxdur
  (`null`, risk STABLE).
- Status dəqiq hesablanmış `colony_hours` ilə müqayisə olunur, yuvarlaqlaşdırılmış
  göstərici ilə deyil.

## Mənbələr

Dataset: `PROJECT_MARS_Dataset_Yekun/` (`sectors.csv`, `resources.csv`,
`sensors_dirty.csv`, `strategies.csv`, `mission_result_template.json`).
