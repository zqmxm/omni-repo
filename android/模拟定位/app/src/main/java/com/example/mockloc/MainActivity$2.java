package com.example.mockloc;
 class MainActivity$2 implements android.content.DialogInterface$OnClickListener {
    final synthetic com.example.mockloc.MainActivity this$0;

    MainActivity$2(com.example.mockloc.MainActivity p1)
    {
        this.this$0 = p1;
        return;
    }

    public void onClick(android.content.DialogInterface p2, int p3)
    {
        try {
            this.this$0.startActivity(new android.content.Intent("android.settings.APPLICATION_DEVELOPMENT_SETTINGS"));
        } catch (android.widget.Toast v2) {
            android.widget.Toast.makeText(this.this$0, "\u6253\u4e0d\u5f00\uff0c\u8bf7\u624b\u52a8\u8fdb\u5165\u8bbe\u7f6e", 1).show();
        }
        return;
    }
}
