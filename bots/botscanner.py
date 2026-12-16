import discord
import csv
import os
from datetime import datetime
from discord.ext import commands
from collections import defaultdict


""" 
This is a unique discord bot that reverse-engineers the closed source event and server management bots using the Discord API, essentially forming a
    closed ecosystem extraction. It scans the activty of other bots in the server by creating a websocket with the hosts, using Discord's Gateway API.
"""

# First configure globs for discord library, since this is designed to run locally, dont worry about a .env folder or anything.
# Remember, the bot will only be up, as long as you are running your python script.
TOKEN = "your token here"
GUILD_ID = "your discord server/guild id"
CHANNEL_ID = "the channel id where you want the bot to scan"  # optional, you could just make the bot commands in the target channel but that can get messy
REACTION_EMOJI = "✅"

# Initialize the discord intent object and set most needed paramters from the docs of "discord" to True
intents = discord.Intents.default()

# Required for commands and reading messages
intents.message_content = True

# obviously, required for reactions, members ids/names and the guild/clan itself
intents.reactions = True
intents.members = True
intents.guilds = True

# needed to receive message + reaction payloads
intents.messages = True

# get the bot commands in a variable with usual/standard prefix
bot = commands.Bot(command_prefix="/", intents=intents)


# Get the csv file number and use the datetime lib to get time of all during command and return the f string thereof
def get_csv_filename():
    now = datetime.now()
    return f"attendance_{now.year}_{now.month:02}.csv"


# already logged function that removes duplicates
def already_logged(pseudo_id, message_id):

    filename = get_csv_filename()
    if not os.path.isfile(filename):
        return False
    with open(filename, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        # Use "EventID" instead of "MessageID"
        return any(
            row["UserID"] == pseudo_id and row["EventID"] == str(message_id)
            for row in reader
        )


# now log user's attendance to the filename
def log_attendance(user_id, username, event_id, response="accepted"):
    filename = get_csv_filename()
    file_exists = os.path.isfile(filename)

    with open(filename, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        # Write header only if file does not exist yet
        if not file_exists:
            writer.writerow(["Timestamp", "UserID", "Username", "EventID", "Response"])

        # Write attendance data row
        writer.writerow(
            [datetime.now().isoformat(), user_id, username, event_id, response]
        )


@bot.event
async def on_ready():
    print(f"Bot is connected as {bot.user}")


"""
--- NOTE --- 
This chunk of comments was for the async payload function, doesnt work for Apollo embeds but DOES if we want to use similar functionality in the future
for normal emoji reactions to messages and log them
-----------------------------------------------------------------------------------------------------------------------------------------------------

# Make an async function for the raw reaction transfer with its payload
    # we need to consider that we have to add the payload for every reaction, and the data we need for that is:
        # 1- the reaction emoji
        # 2- the channel id
        # 3- bot id and member/user id must match

@bot.event
async def on_raw_reaction_add(payload):
    print(f"Detected reaction: '{payload.emoji.name}'")

    if payload.emoji.name != REACTION_EMOJI:
        return
    if payload.channel_id != CHANNEL_ID:
        return
    if payload.user_id == bot.user.id:
        return

    # store the member and "guild" with their corresponding data in simpler vars then:
    guild = bot.get_guild(payload.guild_id)
    member = guild.get_member(payload.user_id)

    # if the member is valid, log their attendance with needed params and print what they attended
    if member:
        log_attendance(member.id, member.name, payload.message_id)
        print(f"{member.name} attended event {payload.message_id}")
-----------------------------------------------------------------------------------------------------------------------------------------------------
"""

# ----- NOTE ----- 
# This has been "commented out" as it is legacy now (v1.0) This command didn't call the 'scan_apollo_events' function but instead,
# did everything in one bot command. I mainly did it for prototyping the "reverse engineering" bit and it's kinda useful if you want to have
# a lightweight embed extraction function built directly into a bot command and not use it anywhere else
"""
@bot.tree.command(name="scan_apollo", description="Scan Apollo event embeds and log attendance.")
@app_commands.describe(limit="Number of messages to scan (default 18, max 100)")
async def scan_apollo(interaction: discord.Interaction, limit: int = 18):

    required_role = discord.utils.get(interaction.user.roles, name="NCO")
    if required_role is None:
        await interaction.response.send_message("You must be an **NCO** to use this command.", ephemeral=True)
        return

    # initialise scanned and logged as 0
    scanned = 0
    logged = 0

    # limit the apollo scans to a max of 100
    limit = min(limit, 100)

    # Ensure CHANNEL_ID is int or convert
    # also, if you dont want to hard-code the channel id and instead want to type the channel id as an argument to the command, you can do so
    target_channel = bot.get_channel(int(CHANNEL_ID))
    if not target_channel:
        await interaction.response.send_message("Failed to fetch the announcements channel.")
        return

    # the thining is "the bot is thinking", which is set to true
    await interaction.response.defer(thinking=True)

    # NOTE -> here on, we will be focusing on scanning the actual apollo messages

    # for every message in the target channel, with the current limit of how many prior messages to scan, we will check if its a message by apollo first
    async for msg in target_channel.history(limit=limit):
        if "Apollo" not in msg.author.name:
            continue
        
        # if it is apollo, increment scanned messages count by 1
        scanned += 1

        # ---- NOTE ----
        # the way Apollo does its ✅, ❌ for example is not the actual emoji, that would be :white_check_mark: and :x: . Rather apollo has its own
        # server side embeds which it displays as those emojis in its default functionality, for attendance of the event as:
        # :accepted: :declined:

        # NOTE: The "embed" object here, refers to an instance of discord.Embed, which is a class provided by the discord.py library representing 
        # a rich content "embed" attached to a Discord message. 
        # Discord allows bots and users to send rich messages containing fields, colors, thumbnails, and descriptions

         
        A typical Apollo embed could be like:
                embed.title: "Training Operation - June 17"

                embed.description: "- Cpl C. Hart\n- Pvt M. Doe"

                embed.fields:

                Field 1: Name = "Accepted ✅", Value = "- PFC Jane\n- LCpl Bob"

                Field 2: Name = "Declined ❌", Value = "- Pvt Ray" 
        

        # then for each embed in the the message embeds, set a list of what embed we want to keep track of ie: here we keep track of attendees and declined
        # but that goes for literally anything else, using any other of apollo's function, thats why the "/show_apollo_embeds" function exists
        # So we are looping through all embed objects attached to a single message 'msg'
        for embed in msg.embeds:
            attendees = []
            declined = []

            # then fo each field in the embeds' fields, check for both accepted and declined
            # embed.fields is a list of named fields in that embed (e.g., "Accepted", "Declined").
            for field in embed.fields:

                # strip them of their standard apollo format, and appent the plain names to the attendees dict, do the same for declined
                # parse the .value of each field to extract user names by "normalising" them
                if "accepted" in field.name.lower():
                    for line in field.value.split("\n"):
                        name = line.strip("- ").strip()
                        if name:
                            attendees.append(name)

                if "declined" in field.name.lower() or "x" in field.name.lower():
                    for line in field.value.split("\n"):
                        name = line.strip("- ").strip()
                        if name:
                            declined.append(name)

            # the embed object description, is how the bot parses each description for each line in the description of event but remember:
            # this condition is outside the field loop, but inside the main msg embed loop so the description embed is here, for this specific use case,
            # showing the 
            if embed.description:
                for line in embed.description.split("\n"):
                    if line.strip().startswith("-"):
                        name = line.strip("- ").strip()
                        if name:
                            attendees.append(name)

            # debug loop for seeing the exact inner workings of the bot embeds in json like format
            for embed in msg.embeds:
                print(embed.to_dict())

            # we then want to get tuples of the names in each of the 2 lists we have so far, and call the normalized_name function on it, 
            # to well... normalize them using list iteration
            normalized_declined = [(normalize_name(name), name) for name in declined]
            normalized_attendees = [(normalize_name(name), name) for name in attendees]

            # append the MAIN list, at global level which is keeping track of mapping the attributes to the id's like we see below
            event_log.append({
                "event_id": msg.id,
                "accepted": normalized_attendees,
                "declined": normalized_declined
            })

            # now im "pretty printing" it so i dont want to see ".username_x" but their actual server name like in a milsim server (Pvt M. Cooper)
            # for every user_id and pretty name in each of the lists ie, "attendees" and "declined", we first want to check if they are already logged
            # by calling the "already_logged" function with the "pseudo_id" to prevent duplicates, and if thats not the casem we append logged by 1
            for user_id, pretty in normalized_attendees:
                pseudo_id = f"{msg.id}-{user_id}"
                if not already_logged(pseudo_id):
                    log_attendance(user_id, pretty, msg.id)
                    logged += 1

            # fore declined we do the same, but we pass the response parameter and check for all declined users
            for user_id, pretty in normalized_declined:
                pseudo_id = f"{msg.id}-{user_id}-declined"
                if not already_logged(pseudo_id):
                    log_attendance(user_id, pretty, msg.id, response="declined")
                    logged += 1

    await interaction.followup.send(
        f"Scanned {scanned} Apollo events, logged {logged} attendees (limit: {limit})."
    )
"""



# This will print embed descriptions so we can see exactly what text is there (for reverse engineering websocket requests of other bots)
@bot.command()
async def show_apollo_embeds(ctx):
    found = 0
    async for msg in ctx.channel.history(limit=50):
        if "Apollo" in msg.author.name:
            found += 1
            for embed in msg.embeds:
                await ctx.send(f"Embed description:\n```{embed.description}```")
    if found == 0:
        await ctx.send("No Apollo messages found in last 50 messages.")


# lets list recent messages and their authors
@bot.command()
async def recent_authors(ctx):
    authors = set()
    async for msg in ctx.channel.history(limit=20):
        authors.add(msg.author.name)
    await ctx.send(f"Recent authors: {', '.join(authors)}")


@bot.command()
async def halp(ctx):
    help_text = """
        **Attendance Bot Commands:**

        `/scan_apollo` — Scans recent Apollo messages and logs users who reacted with ✅ or :accepted:.

        `/leaderboard` — Shows this month's attendance leaderboard, based on unique events attended.

        `/show_apollo_embeds` — Prints the descriptions of recent Apollo embeds for debugging.

        `/recent_authors` — Lists authors of the last 20 messages in the channel.

        > This bot tracks Apollo event reactions to summarize user participation.
        """
    await ctx.send(help_text)


@bot.command()
async def debug_apollo(ctx):
    async for msg in ctx.channel.history(limit=10):
        if "Apollo" in msg.author.name:
            for embed in msg.embeds:
                await ctx.send(
                    f"Embed title: {embed.title}\nDesc:\n```{embed.description}```"
                )
                for field in embed.fields:
                    await ctx.send(
                        f"Field name: {field.name}\nValue:\n```{field.value}```"
                    )


# command to gather Apollo data, cause its CLOSED SOURCE!!
@bot.command()
async def scan_apollo(ctx):
    scanned = 0
    logged = 0

    # find channel by name
    target_channel = bot.get_channel(CHANNEL_ID)
    if not target_channel:
        await ctx.send(f"Failed to fetch the announcements channel.")
        return

    async for msg in target_channel.history(limit=18):
        if "Apollo" not in msg.author.name:
            continue

        scanned += 1
        for embed in msg.embeds:
            attendees = []
            declined = []

            # Case 1: Look inside embed.fields for a field named like ":accepted:"
            for field in embed.fields:
                if "accepted" in field.name.lower():
                    for line in field.value.split("\n"):
                        name = line.strip("- ").strip()
                        if name:
                            attendees.append(name)

                if "declined" in field.name.lower() or "x" in field.name.lower():
                    for line in field.value.split("\n"):
                        name = line.strip("- ").strip()
                        if name:
                            declined.append(name)

            # Case 2: Look inside embed.description (fallback)
            if embed.description:
                lines = embed.description.split("\n")
                for line in lines:
                    if line.strip().startswith("-"):
                        name = line.strip("- ").strip()
                        if name:
                            attendees.append(name)

            # Log each attendee with pseudo ID
            for name in attendees:
                pseudo_id = f"{msg.id}-{name}"
                if not already_logged(pseudo_id, msg.id):
                    log_attendance(
                        name, name, msg.id
                    )  # using 'name' as user_id and username, or Discord user ID if available
                logged += 1
            else:
                print(f"Already logged: {name} with ID {pseudo_id}")

            for name in declined:
                pseudo_id = f"{msg.id}-{name}-declined"
                if not already_logged(pseudo_id, msg.id):
                    log_attendance(name, name, msg.id, response="declined")
                    logged += 1
                else:
                    print(f"Already logged: {name} with ID {pseudo_id}")

    await ctx.send(f"Scanned {scanned} Apollo events, logged {logged} attendees.")


@bot.command(name="scan_all_reactions")
async def scan_all_reactions(ctx):
    """
    Scan recent messages in the channel and log users who reacted with ✅, ❌ or other similar emojis. (like for quick attendance chcks)
    Shows which user used what emoji as well.
    """

    scanned = 0

    # Use a dict to map emojis to usernames {emoji: [usernames]}
    emoji_summary = defaultdict(list)

    # Change `limit`` if you want
    async for msg in ctx.channel.history(limit=50):
        scanned += 1

        # iterate over every reaction in message and find users who reacted
        for reaction in msg.reactions:

            # use list comprehension to get the user and iterate for every user in "users" list, and check for bot reactions cause we wanna skip those
            users = [user async for user in reaction.users()]
            for user in users:
                if user.bot:
                    continue

                # Get display name from guild, we dont want username we want SERVER name so, fetch the Member object from the guild and use .display_name
                member = ctx.guild.get_member(user.id)

                # set display name to member object's display name, if there is a member otherwise use user.name (fallback)
                display_name = member.display_name if member else user.name
                emoji_summary[str(reaction.emoji)].append(display_name)

    # check for reactions
    if not emoji_summary:
        await ctx.send("No reactions found in the last 50 messages.")
        return

    lines = [f"**Reactions Summary (from last {scanned} messages)**\n"]
    for emoji, users in emoji_summary.items():
        unique_users = set(users)
        lines.append(
            f"{emoji} — {len(users)} reaction(s) from: {', '.join(unique_users)}"
        )

    await ctx.send("\n".join(lines))


# The command to show the leaderboard
@bot.command()
async def leaderboard(ctx):
    filename = get_csv_filename()

    if not os.path.isfile(filename):
        await ctx.send("No attendance data for this month yet.")
        return

    attendance = defaultdict(set)  # user_id -> set of accepted event IDs
    declined = defaultdict(set)  # user_id -> set of declined event IDs
    usernames = {}  # user_id -> pretty username

    with open(filename, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            raw_username = row["Username"].strip()
            user_id = raw_username.lower()
            event_id = row["EventID"].strip()
            response = row.get("Response", "accepted").lower()

            usernames[user_id] = raw_username
            if response == "accepted":
                attendance[user_id].add(event_id)
            elif response == "declined":
                declined[user_id].add(event_id)

    total_events = 8  # fix as per your monthly events

    # Sort accepted users by descending attendance count, then username
    accepted_sorted = sorted(
        attendance.items(), key=lambda x: (-len(x[1]), usernames.get(x[0], ""))
    )

    lines = [f"**Attendance Leaderboard {datetime.now().strftime('%B')}**"]
    max_to_print = 40
    count_printed = 0

    # Print accepted attendees (up to max_to_print)
    for i, (user_id, events) in enumerate(accepted_sorted, start=1):
        count = len(events)
        if count == 0:
            continue
        username = usernames.get(user_id, "Unknown")
        lines.append(f"{i}. **{username}** - {count}/{total_events} events ✅")
        count_printed += 1
        if count_printed >= max_to_print:
            break

    if count_printed == 0:
        lines.append("No attendees logged this month.")
    else:
        lines.append(f"\nTotal unique attendees (accepted): {len(attendance)}")

    # Filter declined users to only those who never accepted anything
    declined_only = {
        uid: evts for uid, evts in declined.items() if uid not in attendance
    }

    if declined_only:
        lines.append(f"\n**Declined (❌)**")
        declined_sorted = sorted(
            declined_only.items(), key=lambda x: (-len(x[1]), usernames.get(x[0], ""))
        )
        for i, (user_id, events) in enumerate(declined_sorted, start=1):
            if i + count_printed > max_to_print:
                break
            username = usernames.get(user_id, "Unknown")
            lines.append(
                f"{count_printed + i}. **{username}** - {len(events)} declines ❌"
            )

    # Total unique responders (accepted + declined)
    unique_responders = set(attendance.keys()) | set(declined.keys())
    lines.append(f"\nTotal unique responders: {len(unique_responders)}")

    # Send message (consider splitting if too long)
    message = "\n".join(lines)
    if len(message) > 1900:

        # Optional: split message if too long
        chunks = [message[i : i + 1900] for i in range(0, len(message), 1900)]
        for chunk in chunks:
            await ctx.send(chunk)
    else:
        await ctx.send(message)


# Run the bot with token of server
bot.run(TOKEN)
