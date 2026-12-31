# ფონური კვლევის Worker — საწყისი ჩონჩხი

ეს არის **არაგანთავსებული პროტოტიპი**. ის არ უკავშირდება მომხმარებლის HTML აპს და არ უნდა ჩაითვალოს მოქმედ ფონურ კვლევად.

## რას აკეთებს
- Cloudflare Cron Trigger დღეში ერთხელ იძახებს `scheduled()` handler-ს.
- თემები იკითხება KV გასაღებიდან `research:topics` (JSON სტრიქონების მასივი, მაქსიმუმ 10 თემა).
- Gemini API გასაღები იკითხება მხოლოდ Worker Secret-იდან: `GEMINI_API_KEY`.
- შედეგი ინახება `research:latest`-ში; წინა წარმატებული შედეგი არ იშლება upstream შეცდომისას.
- 429 პასუხი აღირიცხება როგორც `quota_limited`; ფასიან სერვისზე fallback არ არსებობს.
- დღეში ერთი გაშვების გასაღები იცავს განმეორებითი Cron invocation-ისგან.

## მნიშვნელოვანი შეზღუდვა
ეს ვერსია აკეთებს **მოდელის ცოდნაზე დაფუძნებულ თემატურ ანალიზს და არა ინტერნეტში წყაროების დამოუკიდებელ ძიებას**. შედეგში პირდაპირ წერია `sourceVerification: not_performed`. წყაროების მოძიება, ბმულების ფაქტობრივი შემოწმება, შედეგის აპში დაცული მიწოდება და მომხმარებლისთვის ავტორიზებული წვდომა შემდეგ ეტაპზეა. `/health` მხოლოდ სტატუსს აბრუნებს და კვლევის შედეგებს საჯაროდ არ აჩენს.

## ჯერ არ განათავსო
1. შექმენი Cloudflare Workers KV namespace და ჩასვი მისი ID `wrangler.toml`-ში.
2. დააყენე Worker Secret `GEMINI_API_KEY`; გასაღები არ დაამატო კოდში ან GitHub-ში.
3. ჯერ დატოვე `RESEARCH_ENABLED = "false"`.
4. ჩაატარე ადგილობრივი ტესტები და უსაფრთხოების შემოწმება.
5. მხოლოდ ამის შემდეგ განიხილე Cron-ის ჩართვა. უფასო Gemini კვოტა გარანტირებული არ არის.

## თემების მაგალითი
KV key: `research:topics`
Value: `["AI-ის გავლენა მცირე ბიზნესზე","ენერგეტიკის ტექნოლოგიური ტენდენციები"]`

## მოდელის პარამეტრი
`GEMINI_MODEL` არის კონფიგურირებადი; deploy-მდე გადაამოწმე, რომ არჩეული მოდელი ხელმისაწვდომია შენს AI Studio პროექტში და Free Tier-ზე.

## ოფიციალური ტექნიკური ცნობები
- [Cloudflare Scheduled Handler](https://developers.cloudflare.com/workers/runtime-apis/handlers/scheduled/)
- [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
- [Cloudflare Workers KV bindings](https://developers.cloudflare.com/kv/concepts/kv-bindings/)
- [Cloudflare Worker Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
- [Gemini API — generateContent](https://ai.google.dev/api/generate-content)

Cron დრო UTC-ია. Gemini მოდელის დასახელება წინასწარ უნდა გადამოწმდეს Google AI Studio-ში; კონფიგურაციაში მითითებული მოდელი მხოლოდ საწყისი მნიშვნელობაა და მისი ხელმისაწვდომობის გარანტია არ არსებობს.
