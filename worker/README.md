# ფონური კვლევის Worker

Worker-ის კოდი და აპთან ინტეგრაციის endpoint-ები repository-ში არსებობს. თუმცა repository-ის ფაილები და CI ტესტები თავისთავად არ ადასტურებს, რომ მიმდინარე კოდი Cloudflare-ზეა განთავსებული, KV binding/Secrets სწორად არის დაყენებული ან ფონური კვლევა მუშაობს. წინა განთავსების ჩანაწერი არსებობს, მაგრამ მიმდინარე live ვერსია ამ შემოწმების ფარგლებში დადასტურებული არ არის. ამიტომ Worker **არ უნდა ჩაითვალოს მოქმედ ფონურ კვლევად**, სანამ ცოცხალი გარემო და Android Chrome კავშირი არ შემოწმდება.

## რას აკეთებს
- Cloudflare Cron Trigger დღეში ერთხელ იძახებს `scheduled()` handler-ს.
- თემები იკითხება KV გასაღებიდან `research:topics` (JSON სტრიქონების მასივი, მაქსიმუმ 10 თემა).
- RSS/Atom წყაროების URL-ები იკითხება `research:feeds`-იდან (მაქსიმუმ 5); მხოლოდ HTTPS და `ALLOWED_FEED_HOSTS`-ში მითითებული დომენებია დაშვებული.
- Worker იღებს RSS/Atom სათაურებს, თარიღებს, მოკლე აღწერებსა და ბმულებს; შედეგში ინახავს მიღებულ წყაროებს.
- Gemini API გასაღები იკითხება მხოლოდ Worker Secret-იდან: `GEMINI_API_KEY`.
- შედეგი ინახება `research:latest`-ში; წინა წარმატებული შედეგი არ იშლება upstream შეცდომისას.
- `GET /api/latest` აბრუნებს მხოლოდ შენახულ კვლევით შედეგსა და სტატუსს და მოითხოვს `RESEARCH_ACCESS_TOKEN` Worker Secret-ს `Authorization: Bearer ...` ჰედერში; CORS მხოლოდ კონფიგურირებულ origin-ს იღებს.
- Gemini-ის HTTP 429 პასუხი აღირიცხება როგორც `quota_limited`; ქსელური შეცდომა ან timeout — როგორც `upstream_unavailable` კოდით `network_or_timeout`; სხვა არაწარმატებული HTTP პასუხები — როგორც `upstream_error`.
- Gemini-ის ქსელური ჩავარდნისას წინა წარმატებული კვლევა `research:latest`-ში უცვლელი რჩება. სტატუსში არ ინახება API გასაღები ან ნედლი ქსელური შეცდომის ტექსტი.
- ფასიან სერვისზე fallback არ არსებობს.
- დღიური KV გასაღები ამცირებს განმეორებითი Cron გაშვების რისკს; KV ტრანზაქციული lock არ არის, ამიტომ მკაცრი exactly-once გარანტია არ არსებობს.

## სტატუსების მნიშვნელობა
- `success`: ახალი კვლევითი ჩანაწერი შენახულია.
- `quota_limited`: Gemini-მა დააბრუნა HTTP 429; უფასო კვოტა შეიძლება ამოწურული იყოს.
- `upstream_unavailable`: Gemini-მდე ქსელური კავშირი ვერ დამყარდა ან მოთხოვნა timeout-ით დასრულდა.
- `upstream_error`: Gemini-მა დააბრუნა სხვა არაწარმატებული HTTP სტატუსი.
- `no_feed_entries`: დაშვებული feed-ებიდან გამოსაყენებელი ჩანაწერები ვერ მოიძებნა.
- `disabled`: კვლევა კონფიგურაციით გამორთულია.

## მნიშვნელოვანი შეზღუდვა
ეს ვერსია აკეთებს **allowlist-ით შეზღუდულ RSS/Atom არხებში ძიებას და მიღებული ჩანაწერების AI-ანალიზს**. ეს არ არის მთელი ინტერნეტის ძიება და არ ამოწმებს წყაროს მტკიცებების სიმართლეს. შედეგში წერია `sourceVerification: feed_metadata_only`: წყაროს მეტამონაცემები მიღებულია feed-იდან, მაგრამ ფაქტები დამოუკიდებლად გადამოწმებული არ არის. `/api/latest` დაცულია bearer token-ით; `/health` საჯაროა და მხოლოდ არასაიდუმლო სტატუსს აბრუნებს. `file://` აპისთვის `APP_ORIGIN = "null"` იძლევა CORS preflight-ს, მაგრამ ეს origin-ით იდენტიფიკაცია არ არის — მონაცემებს იცავს token. Token ინახება აპის ბრაუზერის localStorage-ში; ამ ბრაუზერის პროფილზე წვდომის მქონე პირს მისი გამოყენება შეეძლება. `/health` მხოლოდ სტატუსს აბრუნებს და კვლევის შედეგებს საჯაროდ არ აჩენს.

## ჯერ არ განათავსო
1. შექმენი Cloudflare Workers KV namespace და ჩასვი მისი ID `wrangler.toml`-ში.
2. დააყენე Worker Secrets `GEMINI_API_KEY` და `RESEARCH_ACCESS_TOKEN` (მინიმუმ 32 შემთხვევითი სიმბოლო); არცერთი არ დაამატო კოდში ან GitHub-ში.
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

## კონფიგურაციის წინასწარი შემოწმება

Worker-ის ფაილების ჩამოტვირთვის შემდეგ, ტერმინალში გაუშვი:

```sh
cd worker
npm test
npm run preflight
```

- `npm test` ამოწმებს Worker-ის ლოგიკასა და კონფიგურაციის შემოწმების სცენარებს.
- `npm run preflight` ამოწმებს `wrangler.toml`-ის აუცილებელ მნიშვნელობებს: Worker-ის სახელს, entry point-ს, ნამდვილ კალენდარულ თარიღს, KV namespace ID-ს, HTTPS აპის origin-ს ან `null`-ს (ლოკალური HTML-ისთვის), მოდელის ფორმატსა და feed hostname allowlist-ს.
- ამჟამინდელ repository კონფიგურაციაზე preflight განზრახ უნდა დასრულდეს `BLOCKED` შედეგით, სანამ KV ID და სხვა რეალური რესურსები/საიდუმლოებები არ იქნება დაყენებული. ეს შეცდომა არ უნდა „გაასწორო“ გამოგონილი მნიშვნელობების ჩასმით.
- `GEMINI_API_KEY` ფაილში არ მოწმდება და არ უნდა ჩაიწეროს `wrangler.toml`-ში ან GitHub-ში. ის ცალკე უნდა დაემატოს Cloudflare Worker Secret-ად.
- წარმატებული preflight არ ნიშნავს, რომ Worker განთავსებულია ან Gemini Free Tier კვოტა ხელმისაწვდომია. ის მხოლოდ ლოკალური კონფიგურაციის შემოწმებაა.

კვლევა ჩართული უნდა დარჩეს `RESEARCH_ENABLED = "false"` მანამდე, სანამ Cloudflare-ის რეალური რესურსები და საიდუმლო პარამეტრები არ იქნება დაყენებული და შემოწმებული.

განთავსების დეტალური, ეტაპობრივი და უსაფრთხო გეგმა იხილე [`DEPLOYMENT.md`](./DEPLOYMENT.md). ამჟამინდელი მდგომარეობით კვლევა გამორთულია და რეალური განთავსება/საიდუმლოებები ჯერ დასაყენებელია.


## Private access

`/api/latest` requires the `RESEARCH_ACCESS_TOKEN` Worker secret via `Authorization: Bearer <token>`. The secret must be at least 32 characters and must never be committed or embedded in the HTML source. `/health` is intentionally public and exposes only non-secret runtime status. For the local `file://` app, `APP_ORIGIN = "null"` permits the browser preflight; this is not an identity boundary, so the bearer token is the actual access control. The app stores the token in local browser storage; anyone with access to that browser profile or exported app configuration may be able to use it.
