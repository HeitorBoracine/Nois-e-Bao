"""A hand-picked list of famous karaoke songs, to browse when nobody knows what to sing.

Each entry is (title, artist, group). Group "br" is Brazilian, "int" is international.
The list is shown in a fixed shuffled order per visitor, ten at a time; picking a song
searches YouTube for its karaoke video only then, so browsing costs nothing.
"""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogSong:
    title: str
    artist: str
    group: str

    @property
    def label(self) -> str:
        return f"{self.title} - {self.artist}"


_BR = [
    ("Evidências", "Chitãozinho & Xororó"),
    ("Pense em Mim", "Leandro & Leonardo"),
    ("Entre Tapas e Beijos", "Leandro & Leonardo"),
    ("Largado às Traças", "Zé Neto & Cristiano"),
    ("Ai Se Eu Te Pego", "Michel Teló"),
    ("Infiel", "Marília Mendonça"),
    ("Todo Mundo Vai Sofrer", "Marília Mendonça"),
    ("Cuidado Que Quebra", "Jorge & Mateus"),
    ("Balada", "Gusttavo Lima"),
    ("Meteoro", "Luan Santana"),
    ("Pra Você", "Paula Fernandes"),
    ("Tempo Perdido", "Legião Urbana"),
    ("Pais e Filhos", "Legião Urbana"),
    ("Faroeste Caboclo", "Legião Urbana"),
    ("Por Enquanto", "Cássia Eller"),
    ("Exagerado", "Cazuza"),
    ("Preciso Dizer Que Te Amo", "Cazuza"),
    ("Pro Dia Nascer Feliz", "Barão Vermelho"),
    ("Garota de Ipanema", "Tom Jobim"),
    ("Trem-Bala", "Ana Vilela"),
    ("Esquinas", "Djavan"),
    ("Flor de Lis", "Djavan"),
    ("Epitáfio", "Titãs"),
    ("Comida", "Titãs"),
    ("Mania de Você", "Rita Lee"),
    ("Ovelha Negra", "Rita Lee"),
    ("Detalhes", "Roberto Carlos"),
    ("Como É Grande o Meu Amor Por Você", "Roberto Carlos"),
    ("Ana Júlia", "Los Hermanos"),
    ("Maria Maria", "Milton Nascimento"),
    ("Velha Infância", "Tribalistas"),
    ("Já Sei Namorar", "Tribalistas"),
    ("Telegrama", "Exaltasamba"),
    ("Depois do Prazer", "Só Pra Contrariar"),
    ("Tá Vendo Aquela Lua", "Exaltasamba"),
    ("Deixa a Vida Me Levar", "Zeca Pagodinho"),
    ("Como Uma Onda", "Lulu Santos"),
    ("Tempos Modernos", "Lulu Santos"),
    ("Garota Nacional", "Skank"),
    ("Primeiros Erros", "Capital Inicial"),
    ("Meu Erro", "Os Paralamas do Sucesso"),
    ("Infinita Highway", "Engenheiros do Hawaii"),
    ("Maluco Beleza", "Raul Seixas"),
    ("Azul da Cor do Mar", "Tim Maia"),
    ("Dias Melhores", "Jota Quest"),
    ("Só os Loucos Sabem", "Charlie Brown Jr."),
    ("Show das Poderosas", "Anitta"),
    ("Sorte Grande", "Ivete Sangalo"),
    ("Sozinho", "Caetano Veloso"),
    ("O Que É O Que É", "Gonzaguinha"),
]

_INT = [
    ("Bohemian Rhapsody", "Queen"),
    ("Don't Stop Me Now", "Queen"),
    ("We Will Rock You", "Queen"),
    ("Another One Bites the Dust", "Queen"),
    ("Don't Stop Believin'", "Journey"),
    ("Sweet Child O' Mine", "Guns N' Roses"),
    ("Livin' on a Prayer", "Bon Jovi"),
    ("Hotel California", "Eagles"),
    ("Wonderwall", "Oasis"),
    ("Africa", "Toto"),
    ("I Will Survive", "Gloria Gaynor"),
    ("Dancing Queen", "ABBA"),
    ("Billie Jean", "Michael Jackson"),
    ("Shape of You", "Ed Sheeran"),
    ("Perfect", "Ed Sheeran"),
    ("Someone Like You", "Adele"),
    ("Rolling in the Deep", "Adele"),
    ("Uptown Funk", "Bruno Mars"),
    ("Just the Way You Are", "Bruno Mars"),
    ("Let It Be", "The Beatles"),
    ("Hey Jude", "The Beatles"),
    ("Imagine", "John Lennon"),
    ("I Want It That Way", "Backstreet Boys"),
    ("Wannabe", "Spice Girls"),
    ("Toxic", "Britney Spears"),
    ("...Baby One More Time", "Britney Spears"),
    ("Girls Just Want to Have Fun", "Cyndi Lauper"),
    ("Total Eclipse of the Heart", "Bonnie Tyler"),
    ("Take On Me", "a-ha"),
    ("Sweet Caroline", "Neil Diamond"),
    ("My Way", "Frank Sinatra"),
    ("Shallow", "Lady Gaga"),
    ("Poker Face", "Lady Gaga"),
    ("Smells Like Teen Spirit", "Nirvana"),
    ("Zombie", "The Cranberries"),
    ("Basket Case", "Green Day"),
    ("Boulevard of Broken Dreams", "Green Day"),
    ("Highway to Hell", "AC/DC"),
    ("Back in Black", "AC/DC"),
    ("Eye of the Tiger", "Survivor"),
    ("The Final Countdown", "Europe"),
    ("Every Breath You Take", "The Police"),
    ("With or Without You", "U2"),
    ("Yellow", "Coldplay"),
    ("Viva la Vida", "Coldplay"),
    ("Fix You", "Coldplay"),
    ("Mr. Brightside", "The Killers"),
    ("Seven Nation Army", "The White Stripes"),
    ("Stand By Me", "Ben E. King"),
    ("Can't Help Falling in Love", "Elvis Presley"),
    ("My Heart Will Go On", "Celine Dion"),
    ("I Will Always Love You", "Whitney Houston"),
    ("I Wanna Dance with Somebody", "Whitney Houston"),
    ("Respect", "Aretha Franklin"),
    ("Despacito", "Luis Fonsi"),
    ("Hips Don't Lie", "Shakira"),
    ("Havana", "Camila Cabello"),
    ("Blinding Lights", "The Weeknd"),
    ("Levitating", "Dua Lipa"),
    ("As It Was", "Harry Styles"),
    ("Someone You Loved", "Lewis Capaldi"),
    ("Counting Stars", "OneRepublic"),
    ("Thinking Out Loud", "Ed Sheeran"),
    ("All of Me", "John Legend"),
    ("Happy", "Pharrell Williams"),
    ("Shake It Off", "Taylor Swift"),
    ("Love Story", "Taylor Swift"),
    ("Sugar", "Maroon 5"),
    ("Girls Like You", "Maroon 5"),
]

CATALOG = [CatalogSong(t, a, "br") for t, a in _BR] + [CatalogSong(t, a, "int") for t, a in _INT]


def shuffled(seed: int) -> list[CatalogSong]:
    """The whole catalog in the order `seed` fixes, Brazilian and international mixed."""
    songs = list(CATALOG)
    random.Random(seed).shuffle(songs)
    return songs


def page(seed: int, offset: int, count: int = 10) -> tuple[list[CatalogSong], bool]:
    """`count` songs from `offset` of the `seed` order, and whether more follow."""
    songs = shuffled(seed)
    chunk = songs[offset : offset + count]
    return chunk, offset + count < len(songs)
