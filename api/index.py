from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi_app import app as main_app

# Vercel @vercel/python bazı örneklerde ASGI callable'ı `app`, bazılarında `asgi_app` olarak bekleyebilir.
# Her iki durumu da karşılayalım.
app = main_app
asgi_app = main_app

# Not: Ana uygulamada CORS mevcut; burada ekstra kurulum yapmıyoruz.


