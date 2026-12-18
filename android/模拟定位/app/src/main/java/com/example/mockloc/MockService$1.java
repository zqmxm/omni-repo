package com.example.mockloc;
 class MockService$1 implements java.lang.Runnable {
    final synthetic com.example.mockloc.MockService this$0;

    MockService$1(com.example.mockloc.MockService p1)
    {
        this.this$0 = p1;
        return;
    }

    public void run()
    {
        if (com.example.mockloc.MockService.access$000(this.this$0)) {
            com.example.mockloc.MockService.access$100(this.this$0);
            com.example.mockloc.MockService.access$200(this.this$0).postDelayed(this, 1000);
            return;
        } else {
            return;
        }
    }
}
