# Rice Leaf Disease Classification — YAZ20411 Derin Öğrenme

DATASET-3 (Rice Leaf Disease): Bacterialblight, Blast, Brownspot, Tungro.

## İçerik

| Dosya | Açıklama |
|---|---|
| `Derin_Ogrenme_Donem_Odevi_Raporu.docx` | Proje raporu. |
| `Rice_Leaf_Disease_Colab.ipynb` | Projenin tamamı: veri bölme ve kopya kontrolleri, baseline CNN, Optuna TPE + Random Search (8 hiperparametre, 25'er deneme), optimize CNN, 4 transfer modeli, test metrikleri, Grad-CAM, Gradio uygulaması. Colab'da (T4 GPU) çalıştırılmıştır; çıktılar hücrelerin altındadır. |
| `Pirinc_Yapragi_Uygulama.html` | Kullanıcı uygulaması: çift tıklayınca tarayıcıda açılır, kurulum ve internet gerektirmez. Seçilen model (MobileNetV3Large) dosyanın içine gömülüdür, tahmin TensorFlow.js ile tarayıcıda yapılır. |
| `model/MobileNetV3Large.weights.h5` | Doğrulama sonuçlarına göre seçilen modelin eğitilmiş ağırlıkları. |
| `model/optuna_tpe_denemeler.csv` | Optuna TPE aramasının bütün denemeleri (ayarlar, doğrulama F1 ve kaybı, durum). |
| `model/random_search_denemeler.csv` | Random Search'ün bütün denemeleri. |
| `model/en_iyi_ayar.json` | Aramanın bulduğu en iyi CNN ayarı. |
| `model/test_karsilastirma.csv` | Altı modelin eğitim, doğrulama ve test metrikleri. |
| `model/veri_bolme.csv` | Her görüntünün sınıfı, grubu ve hangi kümede (train/val/test) olduğu. |

## Uygulamayı çalıştırma

`Pirinc_Yapragi_Uygulama.html` dosyasına çift tıklayın, bir yaprak fotoğrafı seçin; model dört sınıfın olasılığını gösterir.

## Notebook'u çalıştırma

Colab'da açıp T4 GPU seçin. Veri seti `MyDrive/derin/` altında dört sınıf klasörü olarak bulunmalıdır. Çalışma zamanı → Tümünü çalıştır.
