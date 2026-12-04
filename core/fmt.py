import re

EMOJI = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200d]+')
KEYWORDS = ('def class import from return if elif else for while in not and or is None True False try except '
            'finally with as lambda yield pass break continue raise async await function const let var new '
            'public private static void int float double string bool boolean null undefined this fun val '
            'package interface extends implements switch case throw SELECT FROM WHERE INSERT UPDATE DELETE JOIN').split()
TOK = re.compile(r'(?P<c>#.*|//.*)|(?P<s>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|'
                 r'(?P<k>\b(?:' + '|'.join(KEYWORDS) + r')\b)|(?P<n>\b\d+(?:\.\d+)?\b)')
COLORS = {'c': '#8b8fa8', 's': '#a5f3b0', 'k': '#f472b6', 'n': '#fbbf24'}
FENCE = re.compile(r'```(\w*)\n?(.*?)```', re.S)


def strip_emoji(s):
    return EMOJI.sub('', s).strip()


def esc(s):
    return s.replace('&', '&amp;').replace('[', '&bl;').replace(']', '&br;')


def highlight(code):
    out, pos = [], 0
    for m in TOK.finditer(code):
        out.append(esc(code[pos:m.start()]))
        out.append('[color=%s]%s[/color]' % (COLORS[m.lastgroup], esc(m.group())))
        pos = m.end()
    out.append(esc(code[pos:]))
    return ''.join(out)


def code_blocks(text):
    return [(m.group(1) or 'txt', m.group(2).strip('\n')) for m in FENCE.finditer(text)]


def _inline(seg):
    s = esc(seg)
    s = re.sub(r'^\s*#{1,6}\s*', '', s, flags=re.M)
    s = re.sub(r'^\s*[\*\-]\s+', '\u2022 ', s, flags=re.M)
    s = re.sub(r'\*\*(.+?)\*\*', r'[b]\1[/b]', s)
    s = re.sub(r'`([^`]+)`', r'[font=RobotoMono-Regular][color=#f9a8d4]\1[/color][/font]', s)
    return s


def to_markup(text):
    """Chat text -> Kivy markup (bold, inline code, highlighted code blocks). Emojis dropped for Kivy fonts."""
    text = strip_emoji(text)
    out, pos = [], 0
    for m in FENCE.finditer(text):
        out.append(_inline(text[pos:m.start()]))
        out.append('\n[font=RobotoMono-Regular]%s[/font]\n' % highlight(m.group(2).strip('\n')))
        pos = m.end()
    out.append(_inline(text[pos:]))
    return ''.join(out).strip()


def plain_for_speech(text):
    t = FENCE.sub(' code block chat me hai. ', text)
    t = re.sub(r'[*`#_>]', '', t)
    return strip_emoji(t)
