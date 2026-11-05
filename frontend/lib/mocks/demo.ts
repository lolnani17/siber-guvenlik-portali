// DEMO DATA ONLY. Quiz, progress and class analytics have no backend yet (handover §1, §7.5).
// Screens using this module must show <DemoNotice />; API errors never fall back to it.

export const weeklyScores = [
  { week: 1, correct: 4 },
  { week: 2, correct: 5 },
  { week: 3, correct: 6 },
  { week: 4, correct: 6 },
  { week: 5, correct: 7 },
  { week: 6, correct: 7 },
];

export const topicAccuracy = [
  { topic: "SQL injection", correct: 9, total: 10 },
  { topic: "Kimlik doğrulama", correct: 7, total: 9 },
  { topic: "Girdi doğrulama", correct: 5, total: 9 },
  { topic: "XSS", correct: 4, total: 8 },
  { topic: "Oturum yönetimi", correct: 3, total: 7 },
];

export type QuizQuestion = {
  topic: string;
  stem: string;
  options: { key: string; text: string; code?: boolean }[];
};

export const demoQuiz: QuizQuestion[] = [
  {
    topic: "SQL injection",
    stem: "Aşağıdakilerden hangisi kullanıcı girdisini SQL injection'a karşı güvenli biçimde kullanır?",
    options: [
      { key: "A", text: `"SELECT * FROM users WHERE email = '" + email + "'"`, code: true },
      { key: "B", text: `cur.execute("SELECT * FROM users WHERE email = %s", (email,))`, code: true },
      { key: "C", text: "Girdideki tırnak işaretlerini silip sorguya eklemek" },
      { key: "D", text: "Sorguyu stored procedure içinde dize birleştirerek çalıştırmak" },
    ],
  },
  {
    topic: "XSS",
    stem: "Depolanan XSS'i yansıyan XSS'ten ayıran nedir?",
    options: [
      { key: "A", text: "Zararlı betik sunucuda saklanır ve sayfayı açan herkese gelir" },
      { key: "B", text: "Yalnızca POST isteklerinde görülür" },
      { key: "C", text: "Tarayıcı eklentisi gerektirir" },
      { key: "D", text: "Yalnızca HTTPS kullanılmayan sitelerde olur" },
    ],
  },
  {
    topic: "Girdi doğrulama",
    stem: "İzin listesi (allowlist) neden yasak listesinden daha güvenlidir?",
    options: [
      { key: "A", text: "Daha hızlı çalıştığı için" },
      { key: "B", text: "Bütün saldırı kalıplarını önceden bildiği için" },
      { key: "C", text: "Sunucuda daha az bellek kullandığı için" },
      { key: "D", text: "Yalnızca beklenen biçimi kabul edip bilinmeyeni de reddettiği için" },
    ],
  },
];

export const demoResult = {
  week: 6,
  correct: 7,
  total: 10,
  byTopic: [
    { topic: "SQL injection", correct: 4, total: 4 },
    { topic: "Girdi doğrulama", correct: 2, total: 3 },
    { topic: "XSS", correct: 1, total: 3 },
  ],
  mistakes: [
    {
      label: "Soru 6, XSS",
      stem: "Depolanan XSS'i yansıyan XSS'ten ayıran nedir?",
      answer: "Senin cevabın: C. Doğru cevap: A.",
      explanation:
        "Depolanan XSS'te zararlı betik sunucuda saklanır ve sayfayı açan her kullanıcıya gelir; yansıyan XSS'te betik yalnızca o isteğin içinde döner.",
    },
    {
      label: "Soru 9, Girdi doğrulama",
      stem: "İzin listesi (allowlist) neden yasak listesinden daha güvenlidir?",
      answer: "Senin cevabın: B. Doğru cevap: D.",
      explanation:
        "Yasak listesi bilinmeyen saldırı kalıplarını kaçırır; izin listesi yalnızca beklenen biçimi kabul ettiği için bilinmeyeni de reddeder.",
    },
  ],
};

export const classSummary = {
  week: "Hafta 6",
  stats: [
    { value: "7 / 8", label: "bu hafta portala giren öğrenci" },
    { value: "6 / 8", label: "Hafta 6 quizini tamamlayan" },
    { value: "6,4 / 10", label: "Hafta 6 quiz ortalaması" },
    { value: "84", label: "bu hafta Tutor'a sorulan soru" },
  ],
  topics: [
    { topic: "Oturum yönetimi", percent: 41 },
    { topic: "XSS", percent: 48 },
    { topic: "Girdi doğrulama", percent: 55 },
    { topic: "Kimlik doğrulama", percent: 72 },
    { topic: "SQL injection", percent: 86 },
  ],
  notFound: [
    { question: "NoSQL injection nasıl önlenir?", students: 4 },
    { question: "JWT imzası nasıl doğrulanır?", students: 2 },
    { question: "Burp Suite ile istek nasıl değiştirilir?", students: 2 },
  ],
  needsSupport: [
    { name: "Öğrenci A", reason: "Son iki quiz 4 / 10, bu hafta giriş yok" },
    { name: "Öğrenci B", reason: "Hafta 6 quizi tamamlanmadı, 1 Tutor sorusu" },
  ],
  popular: [
    { topic: "SQL injection", count: 31 },
    { topic: "XSS", count: 19 },
    { topic: "Kimlik doğrulama", count: 14 },
  ],
};
