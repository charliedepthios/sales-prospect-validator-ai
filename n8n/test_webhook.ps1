param(
    [string]$WebhookUrl = "http://localhost:5678/webhook-test/social-lead-inbound"
)

Write-Host "=== TEST 1: Instagram Buyer Comment (South Denpasar) ===" -ForegroundColor Cyan
$body1 = @{
    channel = "instagram"
    event_type = "COMMENT"
    username = "@sample_buyer_bali"
    post_caption = "Monthly 125cc Scooter Financing Promo"
    message = "Hi, what is the lowest down payment for the 125cc retro scooter? I live in South Denpasar."
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri $WebhookUrl -Method Post -ContentType "application/json" -Body $body1 | ConvertTo-Json -Depth 6

Write-Host "`n=== TEST 2: Casual TikTok Comment (Anti-Spam Filter) ===" -ForegroundColor Yellow
$body2 = @{
    channel = "tiktok"
    event_type = "COMMENT"
    username = "@casual_viewer99"
    post_caption = "Showroom Staff Comedy Skit"
    message = "Haha this skit is hilarious!!"
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri $WebhookUrl -Method Post -ContentType "application/json" -Body $body2 | ConvertTo-Json -Depth 6

Write-Host "`n=== TEST 3: Inbound WhatsApp Lead (Down Payment Barrier) ===" -ForegroundColor Green
$body3 = @{
    channel = "whatsapp"
    event_type = "WA"
    username = "Sample Lead A"
    phone = "081900012345"
    post_caption = "TikTok Bio Click-to-WhatsApp"
    message = "Hi, I saw your TikTok about the 155cc flagship scooter. I live in South Denpasar and want financing, but I only have IDR 2M ready for down payment this week."
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri $WebhookUrl -Method Post -ContentType "application/json" -Body $body3 | ConvertTo-Json -Depth 6
