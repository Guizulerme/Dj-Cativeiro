
import os

import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
from spotipy.cache_handler import MemoryCacheHandler
from dotenv import load_dotenv

load_dotenv()

spotify = spotipy.Spotify(
    auth_manager=SpotifyClientCredentials(
        client_id=os.getenv('SPOTIFY_CLIENT_ID'),
        client_secret=os.getenv('SPOTIFY_CLIENT_SECRET'),
        cache_handler=MemoryCacheHandler()
    )
)

print('DJ Cativeiro - Teste do Spotify')
print()

pesquisa = input('Qual música deseja pesquisar? ')

resultado = spotify.search(
    q=pesquisa,
    type='track',
    limit=5,
    market='BR'
)

musicas = resultado['tracks']['items']

if not musicas:
    print('Nenhuma música encontrada.')

for numero, musica in enumerate(musicas, start=1):
    nome = musica['name']
    artista = musica['artists'][0]['name']
    link = musica['external_urls']['spotify']

    print(f'{numero}. {nome} - {artista}')
    print(f'Spotify: {link}')
    print()
