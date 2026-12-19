'''Item name normalisation and the Russian label dictionary.'''

from __future__ import annotations
import re

ALIASES = {'gift': 'gift box', 'present': 'gift box', 'boat': 'sailboat', 'sailing boat': 'sailboat', 'bird nest': "bird's nest", 'present box': 'gift box', 'glass': 'broken glass', 'motse': 'mouse'}
RU_NAMES_FILENAME = 'dreamscape_ru_names.txt'
RU_NAMES: dict[str, set[str]] = {}
EN_TO_RU: dict[str, str] = {}

def load_ru_names(path: 'Path') -> 'int':
    if not path.exists():
        return 0
    count = 0
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            if '=' not in line:
                continue
            english, variants = line.split('=', 1)
            english = normalise_en(english)
            if not english:
                continue
            first = variants.split(';')[0].strip()
            if first:
                EN_TO_RU.setdefault(english, first)
            for variant in variants.split(';'):
                key = normalise(variant)
                if key:
                    RU_NAMES.setdefault(key, set()).add(english)
                    count += 1
        continue
    return count

def normalise_en(value: 'str') -> 'str':
    value = value.casefold().replace('’', "'")
    value = re.sub("[^a-z0-9' ]+", ' ', value)
    return re.sub('\\s+', ' ', value).strip()

_NAME_INDEX_CACHE: dict = {}
_RU_ENDINGS = ('ями', 'ами', 'ого', 'его', 'ому', 'ему', 'ыми', 'ими', 'ой', 'ей', 'ий', 'ый', 'ая', 'яя', 'ое', 'ее', 'ов', 'ев', 'ам', 'ям', 'ах', 'ях', 'ом', 'ем', 'ы', 'и', 'а', 'я', 'у', 'ю', 'е', 'о', 'ь', 'й')
_LATIN_TO_CYR = str.maketrans('aceopxykmhtbr', 'асеорхукмнтвг')

def cyrillize(value: 'str') -> 'str':
    '''Latin look-alikes -> Cyrillic, only for words made of look-alikes.'''

    words = []
    for word in value.split():
        if re.fullmatch('[aceopxykmhtbrа-я]+', word) and re.search('[a-z]', word):
            word = word.translate(_LATIN_TO_CYR)
        words.append(word)
    return ' '.join(words)

def ru_stem(value: 'str') -> 'str':
    '''Crude Russian stem so that Карты/Карта, Шарики/Шарик match.'''

    words = []
    for word in value.split():
        if re.search('[а-я]', word) and len(word) > 3:
            for ending in _RU_ENDINGS:
                if not word.endswith(ending):
                    continue
                if not len(word) - len(ending) >= 3:
                    continue
                word = word[:-len(ending)]
                break
            if word.endswith('к') and len(word) > 4:
                word = word[:-1]
        words.append(word)
    return '~' + ' '.join(words)

def build_name_index(known: 'set[str] | list[str]') -> 'dict[str, set[str]]':
    '''Every readable label (English, alias, Russian) -> item keys of `known`.'''

    known_set = set(known)
    cache_key = len(known_set), hash(frozenset(known_set))
    cached = _NAME_INDEX_CACHE.get(cache_key)
    if cached is not None:
        return cached
    index = {}
    for item in known_set:
        index.setdefault(item, set()).add(item)
    for alias, target in ALIASES.items():
        if target in known_set:
            index.setdefault(alias, set()).add(target)
    for label, targets in RU_NAMES.items():
        hit = targets & known_set
        if hit:
            index.setdefault(label, set()).update(hit)
    for label, targets in list(index.items()):
        stem = ru_stem(label)
        index.setdefault(stem, set()).update(targets)
    if len(_NAME_INDEX_CACHE) > 64:
        _NAME_INDEX_CACHE.clear()
    _NAME_INDEX_CACHE[cache_key] = index
    return index
def normalise(value: 'str') -> 'str':
    value = value.casefold().replace('’', "'").replace('ё', 'е')
    value = re.sub("[^a-z0-9а-я' ]+", ' ', value)
    return re.sub('\\s+', ' ', value).strip()
