require "xcodeproj"
Dir.chdir("work") do
  project = Xcodeproj::Project.new("EditorChecks.xcodeproj")
  anchor = project.new_target(:application, "Anchor", :ios, "17.0")
  ui = project.new_target(:ui_test_bundle, "OrchidUITests", :ios, "17.0")
  ui.add_dependency(anchor)
  File.write("Anchor.swift", "import UIKit\n@main class Delegate: UIResponder, UIApplicationDelegate { var window: UIWindow? }\n")
  anchor.add_file_references([project.main_group.new_file("Anchor.swift")])
  ui.add_file_references([project.main_group.new_file("../editor/EditorUI.swift")])
  [anchor,ui].each do |target|
    target.build_configurations.each do |config|
      s=config.build_settings
      s["GENERATE_INFOPLIST_FILE"]="YES"
      s["PRODUCT_BUNDLE_IDENTIFIER"]="org.localtest.#{target.name.downcase}"
      s["SWIFT_VERSION"]="5.0"
      s["TARGETED_DEVICE_FAMILY"]="2"
      s["TEST_TARGET_NAME"]="Anchor" if target == ui
      s.delete("TEST_HOST")
      s.delete("BUNDLE_LOADER")
    end
  end
  project.save
  scheme=Xcodeproj::XCScheme.new
  scheme.configure_with_targets(anchor, ui, launch_target: true)
  scheme.save_as(project.path, "EditorChecks", true)
end
