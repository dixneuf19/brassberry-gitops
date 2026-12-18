# A personal Rex server that starts at boot
{
  config,
  lib,
  ...
}:
let
  rex = config.services.rex.package;
in
{
  users.users.dixneuf19.linger = true;

  # Same shape as the user service of Rex's home-manager module; the login server reuses this server
  systemd.user.services.rex-server = {
    description = "Rex personal server";
    wantedBy = [ "default.target" ];
    environment = {
      TERMINFO_DIRS = "${rex}/share/terminfo";
      GODEBUG = "";
    };
    serviceConfig = {
      ExecStart = "${lib.getExe rex} server run --log-format text";
      Restart = "on-failure";
      RestartSec = 10;
    };
  };
}
