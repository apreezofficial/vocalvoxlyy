# Command line

```
vocalvoxlyy setup [--model chatterbox-turbo] [--yes]
vocalvoxlyy doctor
vocalvoxlyy record --name NAME [--output FILE.voxlyy] [--consent]
vocalvoxlyy create --audio FILE... (--name NAME | --output FILE.voxlyy) [--consent]
vocalvoxlyy speak --voice V --text "..." 
vocalvoxlyy generate --voice V (--text "..." | --text-file F) --output out.mp3
    options: --speed --volume --pitch --seed --device --no-cache
vocalvoxlyy voices list | delete NAME | import FILE | export NAME --output FILE
vocalvoxlyy inspect FILE_OR_NAME
vocalvoxlyy cache clear
vocalvoxlyy serve [--host 127.0.0.1] [--port 8020]
```

`--voice` takes a file path or a stored name. Exit code 0 means success.
