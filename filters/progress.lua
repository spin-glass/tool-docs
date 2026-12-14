-- いまどこか（shared/screen_rules.md の5）。デッキの YAML に `progress: true` と書くと、本編の章ラベル（kicker）を出てくる順に
-- 数え、「問い」「まとめ」「結論」以外の章に番号を付け（章ラベルの前の青い番号）、各枚の右上に進み具合（章の数の棒、いまの章まで青）を
-- 置く。まとめ・結論の枚は全部青。付録（<!-- appendix --> の後）は数えない。章が2つ未満なら何もしない。revealjs だけ。
-- 付録の印を読むため、_quarto.yml で strip-comments.lua と kicker.lua より前に置く。番号は kicker.lua が描く（属性 kicker-n）。
local SKIP = { ["問い"] = true, ["まとめ"] = true, ["結論"] = true }

local function is_appendix(b)
  return b.t == "RawBlock" and b.text:match("^%s*<!%-%-%s*appendix%s*%-%->%s*$") ~= nil
end

local function on(meta)
  local v = meta.progress
  if v == nil then return false end
  if type(v) == "boolean" then return v end
  return pandoc.utils.stringify(v) == "true"
end

function Pandoc(doc)
  if not quarto.doc.is_format("revealjs") or not on(doc.meta) then
    return nil
  end
  local chapters, index, appendix = {}, {}, false
  for _, b in ipairs(doc.blocks) do
    if is_appendix(b) then appendix = true end
    if b.t == "Header" and b.level == 2 and not appendix then
      local k = b.attributes["kicker"]
      if k and not SKIP[k] and not index[k] then
        table.insert(chapters, k)
        index[k] = #chapters
      end
    end
  end
  if #chapters < 2 then return nil end
  local out, cur = pandoc.List({}), 0
  appendix = false
  for _, b in ipairs(doc.blocks) do
    if is_appendix(b) then appendix = true end
    out:insert(b)
    if b.t == "Header" and b.level == 2 and not appendix then
      local k = b.attributes["kicker"]
      local n = k and index[k]
      if n then
        cur = n
        b.attributes["kicker-n"] = tostring(n)
      elseif k == "まとめ" or k == "結論" then
        cur = #chapters
      end
      if n or k == "まとめ" or k == "結論" then
        local bars = {}
        for i = 1, #chapters do
          table.insert(bars, i <= cur and '<i class="on"></i>' or "<i></i>")
        end
        out:insert(pandoc.RawBlock("html", '<div class="ig-progress" aria-hidden="true">' .. table.concat(bars) .. "</div>"))
      end
    end
  end
  doc.blocks = out
  return doc
end
