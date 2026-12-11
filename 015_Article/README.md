# 015 長文發布前檢查

`check_article.py` 是衛教長文／臨床筆記 commit 前的自動檢查。
目錄與 H2 不一致、有 og:image、連到 github.io、視覺元件超量會擋下 commit；
破折號連句、過長段落、文獻缺 DOI 只提醒。

## 換機安裝

```bash
cp 015_Article/pre-commit .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

`.git/hooks/` 不會跟著 clone 走，所以 hook 本體存在這裡一份，換機複製過去即可。

## 手動執行

```bash
python3 015_Article/check_article.py notes/某篇.html        # 單篇
python3 015_Article/check_article.py notes/某篇.html --links # 連文獻連結一起驗
python3 015_Article/check_article.py --staged              # 這次 commit 動到的
```

## 逐篇豁免

視覺元件上限（2 圖 2 表）若經詹醫師指示放寬，在該篇 HTML 裡加一行：

```html
<!-- check: visual-exempt 理由與日期 -->
```

超量會從 ERROR 降為 WARN，理由會印在檢查結果上。全站規則不變。
