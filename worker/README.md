# ფონური კვლევის Worker — საწყისი ჩონჩხი

ეს არის **არაგანთავსებული პროტოტიპი**. ის არ უკავშირდება მომხმარებლის HTML აპს და არ უნდა ჩაითვალოს მოქმედ ფონურ კვლევად.

## რას აკეთებს
- Cloudflare Cron Trigger დღეში ერთხელ იძახებს `scheduled()` handler-ს.
- თემები იკითხება KV გასაღებიდან `research:topics` (JSON სტრიქონების მასივი, მაქსიმუმ 10 თემა).
- RSS/Atom წყაროების URL-ები იკითხება `research:feeds`-იდან (მაქსიმუმ 5); მხოლოდ HTTPS და `ALLOWED_FEED_HOSTS`-ში მითითებული დომენებია დაშვებული.
- Worker იღებს RSS/Atom სათაურებს, თარიღებს, მოკლე აღწერებსა და ბმულებს; შედეგში ინახავს მიღებულ წყაროებს.
- Gemini API გასაღები იკითხება მხოლოდ Worker Secret-იდან: `GEMINI_API_KEY`.
- შედეგი ინახება `research:latest`-ში; წინა წარმატებული შედეგი არ იშლება upstream შეცდომისას.
- `GET /api/latest` აბრუნებს მხოლოდ შენახულ კვლევით შედეგსა და სტატუსს; CORS-ს მხოლოდ ზუსტად მითითებული `APP_ORIGIN` იღებს.
- 429 პასუხი აღირიცხება როგორც `quota_limited`; ფასიან სერვისზე fallback არ არსებობს.
- დღიური KV გასაღები ამცირებს განმეორებითი Cron გაშვების რისკს; KV ტრანზაქციული lock არ არის, ამიტომ მკაცრი exactly-once გარანტია არ არსებობს.

## მნიშვნელოვანი შეზღუდვა
ეს ვერსია აკეთებს **allowlist-ით შეზღუდულ RSS/Atom არხებში ძიებას და მიღებული ჩანაწერების AI-ანალიზს**. ეს არ არის მთელი ინტერნეტის ძიება და არ ამოწმებს წყაროს მტკიცებების სიმართლეს. შედეგში წერია `sourceVerification: feed_metadata_only`: წყაროს მეტამონაცემები მიღებულია feed-იდან, მაგრამ ფაქტები დამოუკიდებლად გადამოწმებული არ არის. `/api/latest` არის საჯარო, მხოლოდ წაკითხვის endpoint ზოგადი კვლევისთვის. CORS მხოლოდ ბრაუზერის შეზღუდვაა და ავტორიზაციას არ წარმოადგენს: endpoint-ის მონაცემებში არ უნდა მოხვდეს პირადი პროფილი, საუბრები, API გასაღებები ან სხვა კონფიდენციალური ინფორმაცია. აპის რეალური origin ჯერ არ არის დადგენილი; ამიტომ `APP_ORIGIN` ცარიელია და ბრაუზერიდან წვდომა გამორთულია. `/health` მხოლოდ სტატუსს აბრუნებს და კვლევის შედეგებს საჯაროდ არ აჩენს.

## ჯერ არ განათავსო
1. შექმენი Cloudflare Workers KV namespace და ჩასვი მისი ID `wrangler.toml`-ში.
2. დააყენე Worker Secret `GEMINI_API_KEY`; გასაღები არ დაამატო კოდში ან GitHub-ში.
3. ჯერ დატოვე `RESEARCH_ENABLED = "false"`.
4. ჩაატარე ადგილობრივი ტესტები და უსაფრთხოების შემოწმება.
5. მხოლოდ ამის შემდეგ განიხილე Cron-ის ჩართვა. უფასო Gemini კვოტა გარანტირებული არ არის.

## თემების მაგალითი
KV key: `research:topics`
Value: `["AI-ის გავლენა მცირე ბიზნესზე","ენერგეტიკის ტექნოლოგიური ტენდენციები"]`

KV key: `research:feeds`
Value: `["https://news.google.com/rss/search?q=AI&hl=ka&gl=GE&ceid=GE:ka"]`

Worker-ის `ALLOWED_FEED_HOSTS` კონფიგურაციაში უნდა დაემატოს `news.google.com`.

## მოდელის პარამეტრი
`GEMINI_MODEL` არის კონფიგურირებადი; deploy-მდე გადაამოწმე, რომ არჩეული მოდელი ხელმისაწვდომია შენს AI Studio პროექტში და Free Tier-ზე.

## ოფიციალური ტექნიკური ცნობები
- [Cloudflare Scheduled Handler](https://developers.cloudflare.com/workers/runtime-apis/handlers/scheduled/)
- [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
- [Cloudflare Workers KV bindings](https://developers.cloudflare.com/kv/concepts/kv-bindings/)
- [Cloudflare Worker Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
- [Gemini API — generateContent](https://ai.google.dev/api/generate-content)

Cron დრო UTC-ია. Gemini მოდელის დასახელება წინასწარ უნდა გადამოწმდეს Google AI Studio-ში; კონფიგურაციაში მითითებული მოდელი მხოლოდ საწყისი მნიშვნელობაა და მისი ხელმისაწვდომობის გარანტია არ არსებობს.
