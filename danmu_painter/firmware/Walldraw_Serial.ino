//Wall Drawing Machine 墙画机 程序 —— 串口直连版（弹幕绘画机器人固件）
//------------------------------------------------------------------------------
// 相比原版 Walldraw.ino 的改动：
//   1. 开机后默认进入【串口模式】：电脑通过 USB 串口一行一行发送 GCode，
//      固件执行完每一行后回 "OK"，主机收到 OK 才发下一行（实时流控 + 进度反馈）。
//   2. 新增 M 指令：
//        M100  握手/心跳        -> 回复 "OK READY"
//        M101  开始一单         -> 回复 "OK START"
//        M102  结束/中止一单    -> 回复 "OK STOP"
//        M109  急停             -> 回复 "OK ESTOP"（仅空闲时响应）
//        M110  回零(0,0)抬笔(物理移动) -> 回复 "OK HOME"
//        M120  蜂鸣提示         -> 回复 "OK BEEP"
//   3. 保留原版按钮菜单作为兜底：无串口数据时
//        KEYDOWN 键 -> 运行内置 demo1() 测试图案
//        KEYENTER 键-> 从 SD 卡绘制 main.nc
//------------------------------------------------------------------------------
// 依赖库（与官方一致）：
//   TinyStepper_28BYJ_48 / Servo / SD / U8x8lib(U8g2)

#include <TinyStepper_28BYJ_48.h>     //步进电机的库
#include <Servo.h>
#include <SD.h>                       //SD库
#include <U8x8lib.h>                  //U8G2的库

#define STEPS_PER_TURN  (2048)  //步进电机一周步长 2048步转360度
#define SPOOL_DIAMETER  (35)    //线轴直径mm
#define SPOOL_CIRC      (SPOOL_DIAMETER * 3.1416)  //线轴周长
#define TPS             (SPOOL_CIRC / STEPS_PER_TURN)  //步距 mm/步

#define step_delay      1   //步进电机每步的等候时间（微秒）
#define TPD             300   //转弯等待时间（毫秒）

#define MAX_SPEED       800.0 //主导轴最大速度（步/秒）28BYJ-48 安全上限约 800
#define MAX_ACCEL       3000.0//加速度（步/秒²）
#define SEGMENT_MM      5.0   //长线切割长度：绳驱 IK 每段近似为直线，5mm 足够直

//两个电机的旋转方向  1正转  -1反转（调节可垂直翻转图像）
//V6.7：V6.6 实测指令(-60,-50)画在右上 → 命令位移被旋转180°
//绳驱雅可比分析：m1、m2 方向同时反 = 局部180°旋转（单个反=90°旋转，即此前"斜杠"的根源）
//故 m1、m2 同时翻转 → 恢复恒等映射（X右为正、Y上为正）
#define M1_REEL_OUT     1      //放出线
#define M1_REEL_IN      -1     //卷入线
#define M2_REEL_OUT     -1     //放出线
#define M2_REEL_IN      1      //卷入线

static long laststep1, laststep2; //当前线长度 记录笔位置
static float motorY = 161;      //电机到原点的垂直距离(A4=161,A3=260)，M112 运行时切换

#define X_SEPARATION  300           //两绳上方的水平距离mm
#define LIMXMAX       ( X_SEPARATION*0.5)   //x轴最大值  0位在画板中心
#define LIMXMIN       (-X_SEPARATION*0.5)   //x轴最小值

#define LIMYMAX         (-250)   //y轴最大值 画板最下方
#define LIMYMIN         (161)    //V6.6：电机线在 y=161。原点(0,0)=静止悬挂点(双线220mm,电机距300 → 垂距sqrt(220^2-150^2)≈161)
                                  //原值250与实况差89mm → 10mm圆畸变为7x12椭圆(推算7.6/11.7与实测吻合)

//抬笔舵机的角度参数（视摆臂安装位置微调）
#define PEN_UP_ANGLE    85 //抬笔
#define PEN_DOWN_ANGLE  70  //落笔

#define PEN_DOWN 1  //笔状态  下笔
#define PEN_UP 0    //笔状态  抬笔

U8X8_SSD1306_128X64_NONAME_HW_I2C u8x8(/* reset=*/ U8X8_PIN_NONE);

struct point { float x; float y; float z; };
struct point actuatorPos;

// plotter position 笔位置.
static float posx;
static float posy;
static float posz;  // pen state
static float feed_rate = 0;

// pen state 笔状态.
static int ps;

/*以下为G代码通讯参数 */
#define BAUD            (115200)    //串口速率
#define MAX_BUF         (64)        //串口行缓冲（G代码行实际<25字符，64足够；省SRAM）

static char line_buf[MAX_BUF];

// Serial comm reception
static int sofar = 0;               // Serial buffer progress

static float mode_scale;   //比例

File myFile;

Servo pen;
#define BEEP_SW 1 //工作完之后蜂鸣器是否提示
#define BEEP A2
#define ADKEY A1
#define KEYDOWN 330
#define KEYENTER 90
#define KEYESC 517

TinyStepper_28BYJ_48 m1; //M1 L步进电机   in1~4端口对应UNO  7 8 9 10
TinyStepper_28BYJ_48 m2; //M2 R步进电机(右)   in1~4端口对应UNO 2 3 5 6（DiagM2蜂鸣诊断确认：原厂不连续接法）

//------------------------------------------------------------------------------
//正向运动计算 - 将L1，L2长度转换为XY坐标
void FK(float l1, float l2,float &x,float &y) {
  float a=l1 * TPS;
  float b=X_SEPARATION;
  float c=l2 * TPS;
  float theta = acos((a*a+b*b-c*c)/(2.0*a*b));
  x = cos(theta)*l1 + LIMXMIN;
  y = sin(theta)*l1 + motorY;
}

//------------------------------------------------------------------------------
//反向运动 - 将XY坐标转换为长度L1，L2
void IK(float x,float y,long &l1, long &l2)
{
  float dy = y - motorY;
  float dx = x - LIMXMIN;
  l1 = round(sqrt(dx*dx+dy*dy) / TPS);
  dx = x - LIMXMAX;
  l2 = round(sqrt(dx*dx+dy*dy) / TPS);
}

//------------------------------------------------------------------------------
//笔状态
void pen_state(int pen_st)
{
  if(pen_st==PEN_DOWN)
  {
    pen.write(PEN_DOWN_ANGLE);
    delay(TPD);
  }
  else
  {
    pen.write(PEN_UP_ANGLE);
    delay(TPD);
  }
  ps=pen_st;
}

void pen_down()
{
  if(ps != PEN_DOWN) pen_state(PEN_DOWN);
}

void pen_up()
{
  //V6.7：每次强制写舵机角度——原来有 if(ps!=PEN_UP) 守卫，
  //状态记录与舵机实际位置一旦漂移就永远不再真正抬笔（归位划痕根因）
  pen.write(PEN_UP_ANGLE);
  if(ps != PEN_UP) delay(TPD);   // 仅状态变化时等舵机稳定
  ps = PEN_UP;
}

//------------------------------------------------------------------------------
//将当前笔位置设置为x,y（不移动电机，仅记录）
static void teleport(float x, float y) {
  posx = x;
  posy = y;
  long l1,l2;
  IK(posx, posy, l1, l2);
  laststep1 = l1;
  laststep2 = l2;
}

//------------------------------------------------------------------------------
//直线移动：双电机并行插补（阻塞执行）
//两电机速度按步数比例缩放（主导轴满速、从动轴按比例），两轴同时到达终点
//→ 在步数空间内轨迹是直线，与 Bresenham 等效，且两轴并行、速度是逐步调用的 4 倍以上
void moveto(float x,float y)
{
  long l1,l2;
  IK(x,y,l1,l2);
  long d1 = l1 - laststep1;
  long d2 = l2 - laststep2;

  long ad1=abs(d1);
  long ad2=abs(d2);
  long md = (ad1>ad2) ? ad1 : ad2;

  if(md > 0)
  {
    //按比例缩放速度/加速度，保证两轴同步到达（比例相同 → 轨迹为直线）
    float r1 = (float)ad1 / md;
    float r2 = (float)ad2 / md;
    if (r1 < 0.01f) r1 = 0.01f;   // 避免速度为 0 卡死
    if (r2 < 0.01f) r2 = 0.01f;
    m1.setSpeedInStepsPerSecond(MAX_SPEED * r1);
    m2.setSpeedInStepsPerSecond(MAX_SPEED * r2);
    m1.setAccelerationInStepsPerSecondPerSecond(MAX_ACCEL * r1);
    m2.setAccelerationInStepsPerSecondPerSecond(MAX_ACCEL * r2);

    //符号映射与原 Bresenham 版完全一致：d1>0 → m1 正向收线方向
    m1.setupRelativeMoveInSteps((long)M1_REEL_IN * d1);
    m2.setupRelativeMoveInSteps((long)M2_REEL_IN * d2);

    while (!m1.motionComplete() || !m2.motionComplete())
    {
      m1.processMovement();
      m2.processMovement();
    }
  }

  laststep1=l1;
  laststep2=l2;
  posx=x;
  posy=y;
}

//------------------------------------------------------------------------------
//长距离移动会走圆弧轨迹，所以将长线切割成短线保持直线形态
static void line_safe(float x,float y) {
  float dx=x-posx;
  float dy=y-posy;
  float len=sqrt(dx*dx+dy*dy);

  if(len<=SEGMENT_MM) {
    moveto(x,y);
    return;
  }
  long pieces=floor(len/SEGMENT_MM);
  float x0=posx;
  float y0=posy;
  float a;
  for(long j=0;j<=pieces;++j) {
    a=(float)j/(float)pieces;
    moveto((x-x0)*a+x0, (y-y0)*a+y0);
  }
  moveto(x,y);
}

void line(float x,float y)
{
  line_safe(x,y);
}

//********************************
void working(void)
{
    u8x8.clear();
    u8x8.draw1x2String(0, 0, "Working");
}

//********************************
void drawfile( String filename)
{
  String rd="";
  int line=0;
  char rr=0;
  myFile = SD.open(filename);
  if (myFile)
  {
    working();
    while (myFile.available()) {
      rr=myFile.read();
      if (rr == char(10))
      {
        line++;
        nc(rd);
        rd="";
      }
      else
      {
        rd+=rr;
      }
    }
    myFile.close();
  }
  else
  {
    u8x8.clear();
    u8x8.drawString(0, 3, "Nofile");
    delay(2000);
  }
}

//********************************
//串口模式：读取一行到 line_buf（遇 \n 返回 true）
//只用 C 字符数组，不用 String —— 避免 SRAM 紧张时的堆损坏
//只接收可打印 ASCII（0x20~0x7E），其余丢弃（过滤 CH340 杂讯）
bool serial_readline()
{
  while (Serial.available() > 0)
  {
    char c = (char)Serial.read();
    if (c == '\n')
    {
      line_buf[sofar] = 0;
      // 去掉首尾空格
      char *s = line_buf;
      while (*s == ' ') s++;
      char *e = s + strlen(s);
      while (e > s && *(e - 1) == ' ') *(--e) = 0;
      if (s != line_buf) memmove(line_buf, s, strlen(s) + 1);
      sofar = 0;
      return true;
    }
    else if (c >= 0x20 && c <= 0x7E)
    {
      if (sofar < MAX_BUF - 1)
      {
        line_buf[sofar++] = c;
        line_buf[sofar] = 0;
      }
      else
      {
        sofar = 0;       // 超长：丢弃重来
        line_buf[0] = 0;
      }
    }
    // 其余字符（\r、乱码字节）一律丢弃
  }
  return false;
}

//********************************
//G 代码行走 char* 解析（只认 X/Y/Z，Z>0 抬笔 Z<=0 落笔）
void nc_line(const char *s)
{
  const char *px = strchr(s, 'X');
  const char *py = strchr(s, 'Y');
  const char *pz = strchr(s, 'Z');
  if (pz)
  {
    float z = atof(pz + 1);
    if (z > 0) pen_up();
    else       pen_down();
  }
  if (px && py)
  {
    line(atof(px + 1), atof(py + 1));
  }
}

//String 版保留给 SD 卡路径（低频调用）
void nc(String st)
{
  char buf[MAX_BUF];
  st.toUpperCase();
  strncpy(buf, st.c_str(), MAX_BUF - 1);
  buf[MAX_BUF - 1] = 0;
  nc_line(buf);
}

//********************************
//处理一条串口指令（M指令或G代码行）—— 全程无 String、无栈上拷贝
//直接在 line_buf 上就地大写（每行读完后 line_buf 都会重写，就地改无副作用）
void serial_execute(char *cmd)
{
  for (char *p = cmd; *p; ++p) *p = toupper(*p);

  if (cmd[0] == 0)
  {
    Serial.println(F("OK"));       // 空行也回OK，避免主机卡住
    return;
  }

  if (cmd[0] == 'M')
  {
    if      (!strncmp(cmd, "M100", 4)) Serial.println(F("OK READY V6.7"));
    else if (!strncmp(cmd, "M101", 4)) Serial.println(F("OK START"));
    else if (!strncmp(cmd, "M102", 4)) Serial.println(F("OK STOP"));
    else if (!strncmp(cmd, "M109", 4)) Serial.println(F("OK ESTOP"));   // 空闲时收到急停也回应
    else if (!strncmp(cmd, "M110", 4)) { pen_up(); line(0,0); Serial.println(F("OK HOME")); }
    else if (!strncmp(cmd, "M111", 4)) {
      // 校准：告诉固件"笔架当前物理位置 = (X,Y)"，只记录不移动（teleport）
      // 用于手动归位/换纸后重建坐标系，之后所有移动都基于该点计算
      float cx = 0, cy = 0;
      const char *px = strchr(cmd, 'X');
      const char *py = strchr(cmd, 'Y');
      if (px) cx = atof(px + 1);
      if (py) cy = atof(py + 1);
      teleport(cx, cy);
      Serial.println(F("OK CAL"));
    }
    else if (!strncmp(cmd, "M112", 4)) {
      // 设置电机到原点的垂直距离（A4=161, A3=260），IK 逆运动学用 motorY 计算
      const char *px = strchr(cmd, 'X');
      if (px) motorY = atof(px + 1);
      Serial.println(F("OK MOTOR"));
    }
    else if (!strncmp(cmd, "M120", 4)) { beep(); Serial.println(F("OK BEEP")); }
    else                               Serial.println(F("ER UNKNOWN"));
    return;
  }

  // G 代码行：执行（阻塞），完成后回 OK
  nc_line(cmd);
  Serial.println(F("OK"));
}

//********************************
void setup() {
  Serial.begin(BAUD);
  pinMode(BEEP,OUTPUT);
  digitalWrite(BEEP,LOW);
  u8x8.begin();
  u8x8.setFont(u8x8_font_amstrad_cpc_extended_r);
  u8x8.draw1x2String(2, 3, "Booting...");

  m1.connectToPins(7,8,9,10); //M1 L步进电机(左)   in1~4端口对应UNO  7 8 9 10
  m2.connectToPins(2,3,5,6);  //M2 R步进电机(右)   in1~4端口对应UNO 2 3 5 6（DiagM2蜂鸣诊断确认：原厂不连续接法）
  m1.setSpeedInStepsPerSecond(MAX_SPEED);
  m1.setAccelerationInStepsPerSecondPerSecond(MAX_ACCEL);
  m2.setSpeedInStepsPerSecond(MAX_SPEED);
  m2.setAccelerationInStepsPerSecondPerSecond(MAX_ACCEL);

  //抬笔舵机
  pen.attach(A0);
  ps=PEN_UP_ANGLE;
  pen.write(ps);

  //将当前笔位置设置为0，0
  teleport(0, 0);
  mode_scale = 1;

  sofar = 0;
  line_buf[0] = 0;

  delay(500);
  u8x8.clear();
  u8x8.draw1x2String(0, 0, "DANMU V6.7");      // 固件版本标识：屏幕显示即烧录成功
  u8x8.drawString(0, 3, "Serial Mode");
  u8x8.drawString(0, 5, "M100 ping");
  // 主机握手：开机即广播就绪
  Serial.println(F("OK READY V6.7"));
}

//********************************
int KeyCheck(void)
{
  int value=0;
  int n = analogRead(ADKEY);
  if(n<1020)
  {
    if(n>(KEYDOWN-10) && n<(KEYDOWN+10)) value=1;
    if(n>(KEYENTER-10) && n<(KEYENTER+10)) value=2;
    if(n>(KEYESC-10) && n<(KEYESC+10)) value=3;
  }
  return value;
}

void beep(void)
{
  int i=5;
  m1.disableMotor();
  m2.disableMotor();
  if (!BEEP_SW) return;
  while(i--)
  {
    digitalWrite(BEEP,HIGH);
    delay(300);
    digitalWrite(BEEP,LOW);
    delay(300);
  }
}

//********************************
void loop() {
  // 1) 串口模式优先：有数据就处理，一行为一条指令
  if (serial_readline())
  {
    serial_execute(line_buf);
    return;
  }

  // 2) 无串口数据时的兜底：按键演示
  int key = KeyCheck();
  if (key == 1)      // KEYDOWN -> 内置测试图案
  {
    while (KeyCheck());   // 等松手
    working();
    demo1();
    beep();
    u8x8.clear();
    u8x8.draw1x2String(0, 0, "DANMU V6.7");
  }
  else if (key == 2) // KEYENTER -> SD 卡 main.nc
  {
    while (KeyCheck());
    if (SD.begin(4))
    {
      pen_up();
      drawfile("main.nc");
      beep();
      u8x8.clear();
      u8x8.draw1x2String(0, 0, "DANMU V6.7");
    }
    else
    {
      u8x8.clear();
      u8x8.draw1x2String(0, 0, "SD Err");
      delay(1500);
      u8x8.clear();
      u8x8.draw1x2String(0, 0, "DANMU V6.7");
    }
  }
  delay(50);   // 稍微让出CPU，避免按键抖动刷屏
}

//蝴蝶曲线（内置测试图案）
void butterfly_curve(int xx,int yy,int lines,int x_scale,int y_scale)
{
  float xa,ya,p,e;
  pen_up();
  moveto(xx,yy + y_scale  * 0.71828);
  pen_down();

  for(float i=0;i<6.28*lines;i+=3.14/90)
  {
    p = i * 3;
    e = 1.0 / (exp(sin(p)) + exp(cos(p)));
    xa = sin(2.0 * i) * e * x_scale;
    ya = cos(i) * e * y_scale;
    moveto(xx + xa, yy + ya);
  }
  pen_up();
}

//心形曲线
void heart_curve(int xx,int yy,float x_scale,float y_scale)
{
  float xa,ya,t;
  pen_up();
  moveto(xx, yy - 0.618 * y_scale);
  pen_down();
  for(t=-3.14;t<=3.14;t+=3.14/90)
  {
    xa = 16 * pow(sin(t),3) * x_scale;
    ya = (13*cos(t) - 5*cos(2*t) - 2*cos(3*t) - cos(4*t)) * y_scale;
    moveto(xx + xa, yy + ya);
  }
  pen_up();
}

void rectangle(float xx,float yy,float dx,float dy,float angle)
{
  float x0=xx, y0=yy;
  float x1=xx+dx, y1=yy+dy;
  float xc=(x0+x1)/2, yc=(y0+y1)/2;
  float xr,yr;
  float a = angle * 3.1416 / 180;
  float ca=cos(a), sa=sin(a);
  pen_up();
  // 四个角
  float pts[4][2] = {{x0,y0},{x1,y0},{x1,y1},{x0,y1}};
  moveto(pts[0][0], pts[0][1]);
  pen_down();
  for(int i=1;i<4;i++)
  {
    xr = (pts[i][0]-xc)*ca - (pts[i][1]-yc)*sa + xc;
    yr = (pts[i][0]-xc)*sa + (pts[i][1]-yc)*ca + yc;
    moveto(xr, yr);
  }
  xr = (pts[0][0]-xc)*ca - (pts[0][1]-yc)*sa + xc;
  yr = (pts[0][0]-xc)*sa + (pts[0][1]-yc)*ca + yc;
  moveto(xr, yr);
  pen_up();
}

void demo1()
{
  // 简单测试：中心画一个心形 + 矩形框
  heart_curve(0, 0, 2.2, 2.2);
  rectangle(-60, -80, 120, 160, 0);
}
