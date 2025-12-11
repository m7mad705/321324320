import discord
from discord.ext import commands
import json
import os
import asyncio
import random
import string

# -----------------------------
# التحميل والتهيئة
# -----------------------------
CONFIG_PATH = "config.json"
KEYS_PATH = "keys.json"

if not os.path.exists(CONFIG_PATH):
    raise FileNotFoundError("❌ config.json غير موجود!")
if not os.path.exists(KEYS_PATH):
    with open(KEYS_PATH, "w", encoding="utf-8") as f:
        json.dump({}, f)

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config = json.load(f)

with open(KEYS_PATH, "r", encoding="utf-8") as f:
    keys_db = json.load(f)

def save_keys():
    with open(KEYS_PATH, "w", encoding="utf-8") as f:
        json.dump(keys_db, f, indent=4, ensure_ascii=False)

def save_config():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4, ensure_ascii=False)

# -----------------------------
# إعداد البوت
# -----------------------------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# -----------------------------
# نماذج التفاعل
# -----------------------------

class UseCodeModal(discord.ui.Modal, title="🔑 استخدام كود تفعيل"):
    code = discord.ui.TextInput(label="الكود", placeholder="QXTOP123456789")

    async def on_submit(self, interaction: discord.Interaction):
        code = self.code.value.strip()
        user = interaction.user
        guild = bot.get_guild(config["guild_id"])
        if not guild:
            await interaction.response.send_message("❌ خطأ في السيرفر.", ephemeral=True)
            return
        if code not in keys_db:
            await interaction.response.send_message("❌ كود غير صحيح.", ephemeral=True)
            return
        entry = keys_db[code]
        if entry.get("suspended"):
            await interaction.response.send_message("❌ الكود معطّل.", ephemeral=True)
            return
        if entry["used_by"] is not None:
            await interaction.response.send_message("❌ مستخدم مسبقًا.", ephemeral=True)
            return

        role = guild.get_role(entry["role_id"])
        if role:
            await user.add_roles(role)
        msg = "✅ تم التفعيل! "
        if entry.get("file_url"):
            msg += f"\n📥 الملف:\n{entry['file_url']}"
        else:
            msg += "تم منحك الرتبة."
        await interaction.response.send_message(msg, ephemeral=True)

        keys_db[code]["used_by"] = str(user.id)
        keys_db[code]["used_at"] = discord.utils.utcnow().isoformat() + "Z"
        save_keys()

class RequestProductModal(discord.ui.Modal, title="📦 طلب سلعة جديدة"):
    name = discord.ui.TextInput(label="اسم السلعة", placeholder="مثال: سبوفر V.2")
    reason = discord.ui.TextInput(label="السبب", style=discord.TextStyle.paragraph, max_length=300)
    
    async def on_submit(self, interaction: discord.Interaction):
        log_ch = bot.get_channel(config.get("logs_channel_id"))
        if log_ch:
            embed = discord.Embed(
                title="طلب سلعة جديدة",
                description=f"**السلعة:** {self.name.value}\n**السبب:** {self.reason.value}",
                color=0xf39c12
            )
            embed.set_footer(text=f"طلب من: {interaction.user}")
            await log_ch.send(embed=embed)
        await interaction.response.send_message("✅ تم إرسال طلبك!", ephemeral=True)

class SearchProductModal(discord.ui.Modal, title="🔍 البحث عن سلعة"):
    query = discord.ui.TextInput(label="اسم السلعة", placeholder="جرافكس")

    async def on_submit(self, interaction: discord.Interaction):
        query = self.query.value.strip()
        results = {}
        for code, data in keys_db.items():
            if query.lower() in data["product_type"].lower():
                if data["used_by"] is None and not data.get("suspended"):
                    if data["product_type"] not in results:
                        results[data["product_type"]] = []
                    results[data["product_type"]].append(code)
        if not results:
            await interaction.response.send_message("❌ لا توجد سلع مطابقة.", ephemeral=True)
            return
        msg = f"🔍 نتائج البحث عن '{query}':\n"
        for prod, codes in results.items():
            msg += f"\n**{prod}** ({len(codes)} جاهز):\n" + "\n".join(f"`{c}`" for c in codes[:10])
        await interaction.response.send_message(msg, ephemeral=True)

# -----------------------------
# القائمة السريعة (استخدام كود + أكوادي)
# -----------------------------

async def send_quick_menu():
    quick_channel_id = config.get("quick_menu_channel_id")
    if not quick_channel_id:
        return

    channel = bot.get_channel(int(quick_channel_id))
    if not channel:
        print("❌ روم القائمة السريعة غير موجود!")
        return

    embed = discord.Embed(
        title="⚡ القائمة السريعة",
        description="اختر خيارك من القائمة أدناه.",
        color=0x3498db,
        timestamp=discord.utils.utcnow()
    )
    embed.set_footer(text="سهل وسريع للاستخدام اليومي")

    select = discord.ui.Select(
        placeholder="اختر خيارًا...",
        options=[
            discord.SelectOption(label="استخدام كود", value="use", emoji="🔑"),
            discord.SelectOption(label="أكوادي", value="mycodes", emoji="📋")
        ]
    )

    async def select_callback(interaction: discord.Interaction):
        choice = select.values[0]
        if choice == "use":
            await interaction.response.send_modal(UseCodeModal())
        elif choice == "mycodes":
            user_id = str(interaction.user.id)
            my_codes = [k for k, v in keys_db.items() if v["used_by"] == user_id]
            if not my_codes:
                await interaction.response.send_message("📭 ليس لديك أي أكواد مستخدمة.", ephemeral=True)
            else:
                msg = "📋 أكوادك المستخدمة:\n" + "\n".join(f"`{c}`" for c in my_codes)
                await interaction.response.send_message(msg, ephemeral=True)

    select.callback = select_callback
    view = discord.ui.View(timeout=None)
    view.add_item(select)

    message_id = config.get("quick_menu_message_id")
    if message_id:
        try:
            msg = await channel.fetch_message(int(message_id))
            await msg.edit(embed=embed, view=view)
            return
        except:
            pass

    new_msg = await channel.send(embed=embed, view=view)
    config["quick_menu_message_id"] = str(new_msg.id)
    save_config()

# -----------------------------
# قائمة الأوامر الكاملة
# -----------------------------

async def send_or_update_commands_menu():
    commands_channel_id = config.get("commands_channel_id")
    if not commands_channel_id:
        print("❌ لم يتم تعيين 'commands_channel_id' في config.json")
        return

    channel = bot.get_channel(int(commands_channel_id))
    if not channel:
        print("❌ روم قائمة الأوامر غير موجود!")
        return

    embed = discord.Embed(
        title="🛒 لوحة تحكم المتجر",
        description="اختر الإجراء الذي تريده من القائمة أدناه.",
        color=0x2ecc71,
        timestamp=discord.utils.utcnow()
    )
    embed.add_field(
        name="🔍 الاستخدام",
        value="• استخدام كود تفعيل\n• البحث عن سلعة",
        inline=False
    )
    embed.add_field(
        name="🛠️ الإدارة",
        value="• إنشاء كود جديد\n• لوحة إنشاء السلع\n• تتبع كود",
        inline=False
    )
    embed.add_field(
        name="📊 المعلومات",
        value="• عرض الإحصائيات\n• عرض أكوادك",
        inline=False
    )
    embed.set_footer(text="✅ اختر من القائمة لتنفيذ الإجراء فورًا")

    select = discord.ui.Select(
        placeholder="اختر إجراء...",
        options=[
            discord.SelectOption(label="استخدام كود", value="use", emoji="🔑"),
            discord.SelectOption(label="إنشاء كود", value="create", emoji="➕"),
            discord.SelectOption(label="بحث عن سلعة", value="search", emoji="🔍"),
            discord.SelectOption(label="إحصائيات", value="stats", emoji="📊"),
            discord.SelectOption(label="أكوادي", value="mycodes", emoji="📋"),
            discord.SelectOption(label="طلب سلعة", value="request", emoji="📦")
        ]
    )

    async def select_callback(interaction: discord.Interaction):
        choice = select.values[0]
        if choice == "use":
            await interaction.response.send_modal(UseCodeModal())
        elif choice == "create":
            if not interaction.user.guild_permissions.administrator:
                await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
                return
            products = list(config["products"].keys())
            if not products:
                await interaction.response.send_message("❌ لا توجد سلع مسجلة!", ephemeral=True)
                return
            product_select = discord.ui.Select(
                placeholder="اختر السلعة لإنشاء كود...",
                options=[discord.SelectOption(label=p, value=p) for p in products[:25]]
            )
            async def product_callback(interaction: discord.Interaction):
                product = product_select.values[0]
                code = "QXTOP" + ''.join(random.choices(string.ascii_letters + string.digits, k=12))
                now = discord.utils.utcnow().isoformat() + "Z"
                keys_db[code] = {
                    "product_type": product,
                    "role_id": config["products"][product]["role_id"],
                    "file_url": config["products"][product].get("file_url"),
                    "created_at": now,
                    "used_by": None,
                    "used_at": None,
                    "suspended": False,
                }
                save_keys()
                await interaction.response.send_message(f"✅ تم إنشاء الكود: `{code}`", ephemeral=True)
                await update_stock_message()
            product_select.callback = product_callback
            view = discord.ui.View(timeout=60)
            view.add_item(product_select)
            await interaction.response.send_message("اختر السلعة:", view=view, ephemeral=True)
        elif choice == "search":
            await interaction.response.send_modal(SearchProductModal())
        elif choice == "stats":
            total = len(keys_db)
            used = sum(1 for k in keys_db.values() if k["used_by"] is not None)
            suspended = sum(1 for k in keys_db.values() if k.get("suspended"))
            embed = discord.Embed(title="📊 إحصائيات المتجر", color=0x1abc9c)
            embed.add_field(name="إجمالي الأكواد", value=str(total))
            embed.add_field(name="مستخدمة", value=str(used))
            embed.add_field(name="معطّلة", value=str(suspended))
            await interaction.response.send_message(embed=embed, ephemeral=True)
        elif choice == "mycodes":
            user_id = str(interaction.user.id)
            my_codes = [k for k, v in keys_db.items() if v["used_by"] == user_id]
            if not my_codes:
                await interaction.response.send_message("📭 ليس لديك أي أكواد مستخدمة.", ephemeral=True)
            else:
                msg = "📋 أكوادك المستخدمة:\n" + "\n".join(f"`{c}`" for c in my_codes)
                await interaction.response.send_message(msg, ephemeral=True)
        elif choice == "request":
            await interaction.response.send_modal(RequestProductModal())

    select.callback = select_callback
    view = discord.ui.View(timeout=None)
    view.add_item(select)
    view.add_item(discord.ui.Button(label="🛠️ لوحة السلع", style=discord.ButtonStyle.green, custom_id="setup_stock"))
    view.add_item(discord.ui.Button(label="📨 دعم", style=discord.ButtonStyle.danger, custom_id="support"))

    message_id = config.get("commands_menu_message_id")
    if message_id:
        try:
            msg = await channel.fetch_message(int(message_id))
            await msg.edit(embed=embed, view=view)
            return
        except:
            pass

    new_msg = await channel.send(embed=embed, view=view)
    config["commands_menu_message_id"] = str(new_msg.id)
    save_config()

# -----------------------------
# معالجة الأزرار
# -----------------------------

@bot.event
async def on_interaction(interaction: discord.Interaction):
    if interaction.type != discord.InteractionType.component:
        return
    cid = interaction.data.get("custom_id", "")
    if cid == "setup_stock":
        if interaction.user.guild_permissions.administrator:
            view = CreateProductView()
            await interaction.response.send_message("✅ لوحة التحكم جاهزة!", view=view, ephemeral=True)
        else:
            await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    elif cid == "support":
        await interaction.response.send_modal(RequestProductModal())
    elif cid.startswith("manage_"):
        code = cid.replace("manage_", "")
        if code in keys_db:
            view = StockManagementView(code)
            await interaction.response.send_message("🛠️ اختر الإجراء:", view=view, ephemeral=True)
        else:
            await interaction.response.send_message("❌ الكود غير موجود.", ephemeral=True)

# -----------------------------
# نظام إدارة المخزون
# -----------------------------

class StockManagementView(discord.ui.View):
    def __init__(self, code: str):
        super().__init__(timeout=180)
        self.code = code

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        admin_role_id = str(config.get("admin_role_id", ""))
        if not admin_role_id or admin_role_id == "0":
            await interaction.response.send_message("❌ لم يتم تعيين رتبة الإدارة.", ephemeral=True)
            return False
        if any(str(r.id) == admin_role_id for r in interaction.user.roles):
            return True
        await interaction.response.send_message("❌ ليس لديك صلاحية إدارة الكود.", ephemeral=True)
        return False

    @discord.ui.button(label="حذف", style=discord.ButtonStyle.red, emoji="🗑️")
    async def delete_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.code in keys_db:
            del keys_db[self.code]
            save_keys()
            await interaction.response.send_message(f"✅ تم حذف الكود: `{self.code}`", ephemeral=True)
            await update_stock_message(interaction.channel)
        else:
            await interaction.response.send_message("❌ الكود غير موجود.", ephemeral=True)

    @discord.ui.button(label="تعليق", style=discord.ButtonStyle.gray, emoji="⏸️")
    async def suspend_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.code in keys_db:
            keys_db[self.code]["suspended"] = True
            save_keys()
            await interaction.response.send_message(f"⏸️ تم تعليق الكود: `{self.code}`", ephemeral=True)
            await update_stock_message(interaction.channel)

    @discord.ui.button(label="إعادة", style=discord.ButtonStyle.green, emoji="▶️")
    async def unsuspend_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.code in keys_db:
            keys_db[self.code]["suspended"] = False
            save_keys()
            await interaction.response.send_message(f"▶️ تم إعادة تفعيل الكود: `{self.code}`", ephemeral=True)
            await update_stock_message(interaction.channel)

    @discord.ui.button(label="إعادة استخدام", style=discord.ButtonStyle.blurple, emoji="🔄")
    async def reset_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.code in keys_db:
            keys_db[self.code]["used_by"] = None
            keys_db[self.code]["used_at"] = None
            save_keys()
            await interaction.response.send_message(f"🔄 تم إعادة استخدام الكود: `{self.code}`", ephemeral=True)
            await update_stock_message(interaction.channel)

# -----------------------------
# كلاسات إضافية
# -----------------------------

class CreateProductModal(discord.ui.Modal, title="➕ إنشاء سلعة جديدة"):
    name = discord.ui.TextInput(label="اسم السلعة", placeholder="سبوفر V.1")
    role_id = discord.ui.TextInput(label="ID الرتبة", placeholder="123456789012345678")
    file_url = discord.ui.TextInput(label="رابط الملف (اختياري)", required=False)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            role_id = int(str(self.role_id).strip())
        except:
            await interaction.response.send_message("❌ ID الرتبة غير صالح.", ephemeral=True)
            return
        name = str(self.name).strip()
        if name in config["products"]:
            await interaction.response.send_message("❌ الاسم مستخدم مسبقًا.", ephemeral=True)
            return
        config["products"][name] = {"role_id": role_id, "file_url": self.file_url.value.strip() or None}
        save_config()
        await interaction.response.send_message(f"✅ تم إضافة: **{name}**", ephemeral=True)

class CreateProductView(discord.ui.View):
    @discord.ui.button(label="➕ إنشاء سلعة جديدة", style=discord.ButtonStyle.green)
    async def create_cb(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreateProductModal())

# -----------------------------
# تحديث المخزون
# -----------------------------

async def update_stock_message(channel=None):
    channel_id = config.get("stock_channel_id")
    message_id = config.get("stock_message_id")
    
    if not channel:
        channel = bot.get_channel(channel_id)
    if not channel:
        print("❌ روم المخزون غير موجود!")
        return

    products_grouped = {}
    for code, data in keys_db.items():
        prod = data["product_type"]
        if prod not in products_grouped:
            products_grouped[prod] = {"ready": [], "used": [], "suspended": []}
        
        if data.get("suspended"):
            products_grouped[prod]["suspended"].append((code, data))
        elif data["used_by"] is None:
            products_grouped[prod]["ready"].append((code, data))
        else:
            products_grouped[prod]["used"].append((code, data))

    embed = discord.Embed(
        title="📦 مخزون الأكواد",
        color=0x2ECC71,
        timestamp=discord.utils.utcnow()
    )
    embed.set_footer(text="🟢 = جاهز | 🔴 = مستخدم | ⚪ = معطّل")

    for product_name in sorted(products_grouped.keys()):
        sections = []
        data = products_grouped[product_name]

        if data["ready"]:
            lines = [f"`{code}` • {data['created_at'].replace('T', ' ')[:16]}" for code, data in data["ready"]]
            sections.append(f"🟢 **جاهز ({len(data['ready'])})**\n" + "\n".join(lines))
        
        if data["used"]:
            lines = [f"`{code}` • {data['used_at'][:16] if data['used_at'] else '...'}" for code, data in data["used"]]
            sections.append(f"🔴 **مستخدم ({len(data['used'])})**\n" + "\n".join(lines))
        
        if data["suspended"]:
            lines = [f"`{code}` • {data['created_at'].replace('T', ' ')[:16]}" for code, data in data["suspended"]]
            sections.append(f"⚪ **معطّل ({len(data['suspended'])})**\n" + "\n".join(lines))

        if sections:
            category = "📦 أخرى"
            if "جرافكس" in product_name:
                category = "🎨 جرافكس"
            elif "سبوفر" in product_name or "V." in product_name:
                category = "⚡ سبوفر"
            elif "رتب" in product_name or "role" in product_name.lower():
                category = "🛡️ رتب"
            
            embed.add_field(
                name=f"{category} | {product_name}",
                value="\n\n".join(sections),
                inline=False
            )

    if not products_grouped:
        embed.description = "📭 لا توجد أكواد في المخزون."

    # أزرار الإدارة لكل كود
    view = discord.ui.View(timeout=None)
    for code in list(keys_db.keys())[:15]:
        view.add_item(discord.ui.Button(
            label=f"⚙️ {code[:7]}",
            custom_id=f"manage_{code}",
            style=discord.ButtonStyle.secondary
        ))

    if message_id:
        try:
            msg = await channel.fetch_message(int(message_id))
            await msg.edit(embed=embed, view=view)
            return
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as e:
            print(f"[WARN] تعذر تعديل الرسالة ({e}), سأُرسل واحدة جديدة...")
            config["stock_message_id"] = None
            save_config()

    try:
        new_msg = await channel.send(embed=embed, view=view)
        config["stock_message_id"] = str(new_msg.id)
        save_config()
    except Exception as e:
        print(f"[ERROR] فشل إرسال رسالة المخزون: {e}")

# -----------------------------
# التشغيل
# -----------------------------

@bot.event
async def on_ready():
    print(f"✅ {bot.user} جاهز!")
    
    # تشغيل القائمة السريعة
    try:
        await send_quick_menu()
        print("✅ القائمة السريعة جاهزة!")
    except Exception as e:
        print(f"[ERROR] فشل إرسال القائمة السريعة: {e}")
    
    # تشغيل قائمة الأوامر الكاملة
    try:
        await send_or_update_commands_menu()
        print("✅ قائمة الأوامر جاهزة!")
    except Exception as e:
        print(f"[ERROR] فشل إرسال قائمة الأوامر: {e}")
    
    # تحديث المخزون
    async def stock_loop():
        while True:
            await update_stock_message()
            await asyncio.sleep(20)
    bot.loop.create_task(stock_loop())

    # تحديث القوائم كل 60 ثانية
    async def menu_loop():
        while True:
            await asyncio.sleep(60)
            await send_or_update_commands_menu()
            await send_quick_menu()
    bot.loop.create_task(menu_loop())

bot.run(config["bot_token"])