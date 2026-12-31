/**
 * Koddaki hazır sertifikaların PDF eşlemesi (panelden değiştirilince kullanılmaz).
 * Dosyalar: public/sertifikalar/
 * Sıra, translations içindeki certificateItems sırasıyla birebir aynıdır.
 */
export const CERTIFICATE_FILES = [
  '/sertifikalar/ml-bootcamp-tech-istanbul.pdf', // Makine Öğrenmesi Bootcamp — Tech Istanbul
  '/sertifikalar/advanced-algorithms-btk.pdf', // İleri Düzey Algoritmalar ve Veri Yapıları — BTK
  '/sertifikalar/algorithm-design-btk.pdf', // Algoritma Tasarımı — BTK
  '/sertifikalar/data-modeling-btk.pdf', // Veri Modelleme — BTK
  '/sertifikalar/cpp-udemy.pdf', // Sıfırdan C++ — Udemy
  '/sertifikalar/intro-it-btk.pdf', // Bilgi Teknolojilerine Giriş — BTK
  '/sertifikalar/linkedin-profile-btk.pdf', // LinkedIn'de Etkili Profil — BTK
] as const;
