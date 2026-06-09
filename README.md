# jupyter_landing
Allow jupyter notebook to open local files using local editor.

It works by opening a tiny server that recieves a filename and optionally a position to jump to.

This is fairly safe given that
 - It is on the localhost
 - Exposes no data, so about the worst a person could do is annoy you by popping up million copies of the same file.
