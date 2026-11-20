import { NextResponse, type NextRequest } from "next/server";
import { isAuthorized } from "@/lib/basic-auth";

/**
 * Khóa toàn bộ trang bằng mật khẩu chung khi chia sẻ demo ra ngoài (ngrok).
 * Chỉ bật khi tiến trình được chạy với biến DEMO_PASSWORD; chạy trên máy như thường thì không ảnh hưởng.
 */
export function proxy(request: NextRequest) {
  const password = process.env.DEMO_PASSWORD;
  if (!password || isAuthorized(request.headers.get("authorization"), password)) return NextResponse.next();
  return new NextResponse("Cần mật khẩu demo của nhóm.", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="IELTS Agent demo", charset="UTF-8"' },
  });
}
